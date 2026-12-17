"""HTTP endpoints for suggestion review and clinical coding suggestions."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4
from flask import Blueprint, current_app, jsonify, request
from flask.typing import ResponseReturnValue
from ..extensions import db
from ..models import EncounterModel, SuggestionModel, QueryModel
from ..services.workflow import refresh_encounter_status

bp = Blueprint("suggestions", __name__)


@bp.post("/suggestions/<sugg_id>/decision")
def decision(sugg_id: str) -> ResponseReturnValue:
    """Accept or reject a pending suggestion and refresh its encounter.

    Args:
        sugg_id: Pending suggestion identifier to decide.
    """
    data = request.get_json(silent=True)
    if (
        not isinstance(data, dict)
        or data.get("decision") not in ("accepted", "rejected")
        or not data.get("coder_id")
    ):
        return jsonify(error="decision and coder_id are required"), 400
    s = db.session.get(SuggestionModel, sugg_id)
    if s is None:
        return jsonify(error="Suggestion not found"), 404
    if s.status != "pending":
        return jsonify(error="Suggestion is not pending"), 409
    s.status = data["decision"]
    e = db.session.get(EncounterModel, s.enc_id)
    refresh_encounter_status(e)
    db.session.commit()
    return jsonify(s.to_dict())


@bp.post("/encounters/<enc_id>/suggest")
def suggest(enc_id: str) -> ResponseReturnValue:
    """Generate evidence-backed code suggestions for an encounter.

    Args:
        enc_id: Encounter identifier to process.
    """
    from pathlib import Path
    from coding.reference.load_code_sets import load_icd10
    from coding.suggest.sentences import split_sentences
    from coding.suggest.rules import generate_rule_candidates
    from coding.suggest.classifier import CodeSuggestionClassifier
    from coding.routing.confidence import check_confidence

    e = db.session.get(EncounterModel, enc_id)
    if e is None:
        return jsonify(error="Encounter not found"), 404
    if e.status in ("final", "grouped"):
        return jsonify(error="Encounter is already final"), 409
    sets = load_icd10(Path("data"))
    classifier = CodeSuggestionClassifier()
    made = []
    made_queries = []
    try:
        for note in e.notes:  # type: ignore[attr-defined]
            sentences = split_sentences(note.text)
            for cand in classifier.score_candidates(
                generate_rule_candidates(sentences, sets, e.dos)
            ):
                sentence_no = cand.get("sentence_number", 0)
                evidence = cand.get("evidence", "")
                if sentence_no < 1 or not evidence.strip():
                    continue
                system = cand.get("system", "")
                typ = "px" if "PCS" in system else "dx"
                row = SuggestionModel(
                    sugg_id=str(uuid4()),
                    enc_id=e.enc_id,
                    code=cand["code"],
                    code_set_id=cand["code_set_id"],
                    type=typ,
                    confidence=cand["confidence"],
                    evidence_note_id=note.note_id,
                    evidence_sentence_no=sentence_no,
                    evidence_text=evidence,
                    status=check_confidence(cand["confidence"]),
                )
                db.session.add(row)
                # Persist the parent before adding its FK-dependent query. The
                # ORM has no relationship edge for this nullable scalar FK, so
                # relying on unit-of-work ordering can insert the query first.
                db.session.flush()
                made.append(row)
                if row.status == "queried":
                    now = datetime.now(timezone.utc).replace(tzinfo=None)
                    query = QueryModel(
                        query_id=str(uuid4()),
                        enc_id=e.enc_id,
                        sugg_id=row.sugg_id,
                        question=f"Please clarify documentation supporting {row.code}: {evidence}",
                        options=[
                            "confirmed",
                            "not confirmed",
                            "other",
                            "clinically undetermined",
                        ],
                        status="open",
                        created_at=now,
                        due_at=now + timedelta(hours=48),
                    )
                    db.session.add(query)
                    made_queries.append(query)
        if request.args.get("simulate_error") == "true" and current_app.testing:
            raise RuntimeError("Simulated transaction failure")
        if made:
            e.status = (
                "queried" if any(x.status == "queried" for x in made) else "suggested"
            )
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        if str(exc) == "Simulated transaction failure":
            return jsonify(error="Simulated rollback"), 500
        raise
    return jsonify(
        enc_id=enc_id,
        suggestions=[x.to_dict() for x in made],
        queries=[x.to_dict() for x in made_queries],
    )
