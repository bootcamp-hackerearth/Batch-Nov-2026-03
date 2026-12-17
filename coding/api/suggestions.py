"""Suggestion generation and coder decision endpoints."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from flask import Blueprint, jsonify, request

from coding.api.errors import APIError
from coding.api.helpers import get_icd10_sets, require_json
from coding.routing.confidence import route_suggestion
from coding.suggest.classifier import CodeSuggestionClassifier
from coding.suggest.evidence import EvidenceProcessor
from coding.suggest.rules import generate_rule_candidates
from coding.suggest.sentences import split_sentences
from extensions import db
from models import Code, CodeSet, Encounter, Query, Suggestion

suggestions_bp = Blueprint("suggestions", __name__, url_prefix="/api/v1")


@suggestions_bp.post("/encounters/<enc_id>/suggest")
def suggest_codes(enc_id: str):
    enc = db.session.get(Encounter, enc_id)
    if enc is None:
        raise APIError(f"Encounter '{enc_id}' not found.", 404)
    if enc.status in ("final", "grouped"):
        raise APIError(f"Encounter '{enc_id}' is already {enc.status}.", 409)

    icd10_sets = get_icd10_sets()
    classifier = CodeSuggestionClassifier()
    evidence_proc = EvidenceProcessor()
    created_suggestions: list[dict[str, Any]] = []

    try:
        for note in enc.notes:
            sentences = split_sentences(note.text)
            candidates = generate_rule_candidates(
                sentences=sentences,
                code_sets=icd10_sets,
                dos=enc.dos,
            )
            scored = classifier.score_candidates(candidates)
            items = evidence_proc.generate_suggestions(
                candidates=scored,
                enc_id=enc.enc_id,
                evidence_note_id=note.note_id,
                sentences=sentences,
            )

            for item in items:
                code_set_id = str(item["code_set_id"])
                code_val = str(item["code"])
                ref_set = icd10_sets.get(code_set_id)
                ref_code = ref_set.get_code(code_val) if ref_set else None
                related = ref_set.get_related_codes(code_val) if ref_set else []
                alt_code = related[0].code if related else f"{code_val}-ALT"

                status, query_obj = route_suggestion(
                    enc.enc_id,
                    float(item["confidence"]),
                    code_val,
                    alt_code,
                )

                if db.session.get(CodeSet, code_set_id) is None and ref_set is not None:
                    sys_name = "ICD10CM" if ref_set.system == "ICD-10-CM" else "ICD10PCS"
                    db.session.add(
                        CodeSet(
                            code_set_id=code_set_id,
                            system=sys_name,
                            version=ref_set.version,
                            effective_from=ref_set.effective_from,
                            effective_to=ref_set.effective_to,
                        )
                    )
                    db.session.flush()
                if db.session.get(Code, (code_set_id, code_val)) is None:
                    db.session.add(
                        Code(
                            code_set_id=code_set_id,
                            code=code_val,
                            description=(ref_code.description[:512] if ref_code else code_val),
                            billable=(ref_code.billable if ref_code else True),
                        )
                    )
                    db.session.flush()

                sugg = Suggestion(
                    sugg_id=str(item["sugg_id"]),
                    enc_id=enc.enc_id,
                    code=code_val,
                    code_set_id=code_set_id,
                    type=str(item["type"]),
                    confidence=Decimal(str(round(float(item["confidence"]), 3))),
                    evidence_note_id=note.note_id,
                    evidence_sentence_no=int(item["evidence_sentence_no"]),
                    evidence_text=str(item["evidence_text"]),
                    status=status,
                )
                db.session.add(sugg)
                created_suggestions.append(sugg.to_dict())

                if query_obj is not None:
                    db.session.add(
                        Query(
                            query_id=query_obj.query_id,
                            enc_id=enc.enc_id,
                            question=query_obj.question,
                            options=query_obj.options,
                            status=query_obj.status,
                            created_at=query_obj.created_at,
                            due_at=query_obj.due_at,
                        )
                    )
                    enc.status = "queried"

        if enc.status == "open":
            enc.status = "suggested"

        if request.args.get("simulate_error") == "true":
            raise RuntimeError("Simulated database error for rollback verification.")

        db.session.commit()
    except APIError:
        db.session.rollback()
        raise
    except Exception as exc:
        db.session.rollback()
        raise APIError(f"Suggestion generation failed: {exc}", 500) from exc

    return jsonify({"enc_id": enc.enc_id, "suggestions": created_suggestions}), 200


@suggestions_bp.post("/suggestions/<sugg_id>/decision")
def decide_suggestion(sugg_id: str):
    data = require_json()
    decision = str(data.get("decision", "")).strip().lower()
    if decision not in ("accept", "reject"):
        raise APIError("Field 'decision' must be 'accept' or 'reject'.", 400)
    if not data.get("coder_id"):
        raise APIError("Missing required field 'coder_id'.", 400)

    sugg = db.session.get(Suggestion, sugg_id)
    if sugg is None:
        raise APIError(f"Suggestion '{sugg_id}' not found.", 404)
    if sugg.status != "pending":
        raise APIError(f"Suggestion '{sugg_id}' is '{sugg.status}', not pending.", 409)

    sugg.status = "accepted" if decision == "accept" else "rejected"
    enc = sugg.encounter
    if all(s.status in ("accepted", "rejected") for s in enc.suggestions):
        enc.status = "coded"

    db.session.commit()
    return jsonify({"status": sugg.status}), 200
