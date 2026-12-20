"""Suggestion generation and confidence routing service reusing CLI modules."""

from __future__ import annotations

from typing import Any

from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.models.note import NoteModel
from coding.api.models.query import QueryModel
from coding.api.models.suggestion import SuggestionModel
from coding.api.services.code_validation_service import (
    build_active_code_sets_from_db,
    find_related_code_for_query,
)
from coding.routing.batch import process_batch
from coding.suggest.classifier import CodeSuggestionClassifier
from coding.suggest.evidence import EvidenceProcessor
from coding.suggest.rules import generate_rule_candidates
from coding.suggest.sentences import split_sentences


class NoActiveCodeSetsError(ValueError):
    """Raised when no DOS-active ICD-10 code sets are loaded in the database."""


def generate_and_route_suggestions(
    encounter: EncounterModel,
    notes: list[NoteModel],
    existing_keys: set[tuple[str, str]] | None = None,
) -> tuple[list[SuggestionModel], list[QueryModel]]:
    """Run sentences -> rules -> classifier -> evidence -> confidence routing.

    Suggestions with confidence >= 0.80 are routed to 'pending'.
    Suggestions with confidence < 0.80 are routed to 'queried' and automatically
    generate an open clinician QueryModel linked to the suggestion.
    Any (code_set_id, code) pair already in ``existing_keys`` is skipped to prevent duplicates.
    """
    active_code_sets = build_active_code_sets_from_db(encounter.dos)
    if not active_code_sets:
        raise NoActiveCodeSetsError(
            f"No active ICD-10 code sets found in database for DOS {encounter.dos.isoformat()}. "
            "Import code sets before generating suggestions."
        )

    classifier = CodeSuggestionClassifier()
    evidence_processor = EvidenceProcessor()
    best_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    skip_keys = existing_keys or set()

    for note in notes:
        sentences = split_sentences(note.text)
        candidates = generate_rule_candidates(
            sentences=sentences,
            code_sets=active_code_sets,
            dos=encounter.dos,
        )
        scored_candidates = classifier.score_candidates(candidates)
        note_suggestions = evidence_processor.generate_suggestions(
            candidates=scored_candidates,
            enc_id=encounter.enc_id,
            evidence_note_id=note.note_id,
            sentences=sentences,
        )

        for item in note_suggestions:
            key = (str(item["code_set_id"]), str(item["code"]))
            if key in skip_keys:
                continue
            existing = best_by_key.get(key)
            if existing is None or float(item["confidence"]) > float(existing["confidence"]):
                best_by_key[key] = item

    ranked_items = sorted(
        best_by_key.values(),
        key=lambda item: (
            0 if item["type"] == "dx" else 1,
            -float(item["confidence"]),
            int(item["evidence_sentence_no"]),
            str(item["code"]),
        ),
    )

    if not ranked_items:
        return [], []

    related_codes: dict[str, str] = {}
    batch_payload: list[dict[str, Any]] = []
    for item in ranked_items:
        cs = active_code_sets[item["code_set_id"]]
        code = str(item["code"])
        related_codes[code] = find_related_code_for_query(cs, code)
        batch_payload.append(
            {
                "sugg_id": str(item["sugg_id"]),
                "enc_id": encounter.enc_id,
                "code": code,
                "confidence": float(item["confidence"]),
            }
        )

    routed_results = list(process_batch(batch_payload, related_codes))

    saved_suggestions: list[SuggestionModel] = []
    saved_queries: list[QueryModel] = []

    for item, (routed_item, domain_query) in zip(ranked_items, routed_results):
        suggestion = SuggestionModel(
            sugg_id=str(item["sugg_id"]),
            enc_id=encounter.enc_id,
            code=str(item["code"]),
            code_set_id=str(item["code_set_id"]),
            type=str(item["type"]),
            confidence=float(item["confidence"]),
            evidence_note_id=str(item["evidence_note_id"]),
            evidence_sentence_no=int(item["evidence_sentence_no"]),
            evidence_text=str(item["evidence_text"]),
            status=str(routed_item["status"]),
        )
        db.session.add(suggestion)
        saved_suggestions.append(suggestion)

        if domain_query is not None:
            query_model = QueryModel(
                query_id=domain_query.query_id,
                enc_id=encounter.enc_id,
                sugg_id=suggestion.sugg_id,
                question=domain_query.question,
                options=domain_query.options,
                status=domain_query.status,
                created_at=domain_query.created_at,
                due_at=domain_query.due_at,
            )
            db.session.add(query_model)
            saved_queries.append(query_model)

    if saved_queries:
        encounter.status = "queried"
    elif encounter.status == "open":
        encounter.status = "suggested"
    return saved_suggestions, saved_queries
