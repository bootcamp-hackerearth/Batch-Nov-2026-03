"""Clinician query lifecycle service reusing coding.routing.queries.Query."""

from __future__ import annotations

from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.models.query import QueryModel, utc_now
from coding.api.models.suggestion import SuggestionModel
from coding.routing.exceptions import (
    InvalidQueryOptionsError,
    InvalidResponseError,
    QueryStatusError,
)
from coding.routing.queries import Query


def _rehydrate_domain_query(query_model: QueryModel) -> Query:
    """Reconstruct a routing.Query instance from a persisted QueryModel."""
    domain_query = object.__new__(Query)
    domain_query.query_id = query_model.query_id
    domain_query.enc_id = query_model.enc_id
    domain_query.question = query_model.question
    domain_query.options = list(query_model.options or [])
    domain_query.response = query_model.response
    domain_query.status = query_model.status
    domain_query.created_at = query_model.created_at
    domain_query.due_at = query_model.due_at
    return domain_query


def _dedupe_options(options: list[str]) -> list[str]:
    """Remove duplicate options while preserving order (case-insensitive)."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for opt in options:
        text = opt.strip()
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


UNRESOLVED_QUERY_STATUSES = ("open", "escalated")


def _sync_after_query_resolved(query_model: QueryModel) -> None:
    """Update linked suggestion and encounter status once a query is answered or closed."""
    if query_model.status not in ("answered", "closed"):
        return

    if query_model.sugg_id:
        suggestion = db.session.get(SuggestionModel, query_model.sugg_id)
        if suggestion is not None and suggestion.status == "queried":
            remaining_sugg_queries = (
                db.session.query(QueryModel)
                .filter(
                    QueryModel.sugg_id == suggestion.sugg_id,
                    QueryModel.query_id != query_model.query_id,
                    QueryModel.status.in_(UNRESOLVED_QUERY_STATUSES),
                )
                .count()
            )
            if remaining_sugg_queries == 0:
                suggestion.status = "pending"

    encounter = db.session.get(EncounterModel, query_model.enc_id)
    if encounter is not None and encounter.status == "queried":
        remaining_enc_queries = (
            db.session.query(QueryModel)
            .filter(
                QueryModel.enc_id == encounter.enc_id,
                QueryModel.query_id != query_model.query_id,
                QueryModel.status.in_(UNRESOLVED_QUERY_STATUSES),
            )
            .count()
        )
        if remaining_enc_queries == 0:
            suggestions = (
                db.session.query(SuggestionModel)
                .filter_by(enc_id=encounter.enc_id)
                .all()
            )
            if suggestions and all(s.status in ("accepted", "rejected") for s in suggestions):
                encounter.status = "coded"
            elif suggestions:
                encounter.status = "suggested"
            else:
                encounter.status = "open"


def create_query_record(
    encounter: EncounterModel,
    question: str,
    options: list[str],
    sugg_id: str | None = None,
) -> QueryModel:
    """Create and stage a QueryModel using routing.Query rules (48h due date, required options)."""
    if not isinstance(question, str) or not question.strip():
        raise InvalidQueryOptionsError("Question is required")

    if not isinstance(options, list) or not all(isinstance(o, str) and o.strip() for o in options):
        raise InvalidQueryOptionsError("Options must be a list of non-empty strings")

    cleaned_options = _dedupe_options(options)
    domain_query = Query(encounter.enc_id, question.strip(), cleaned_options)
    final_options = _dedupe_options(domain_query.options)

    query_model = QueryModel(
        query_id=domain_query.query_id,
        enc_id=encounter.enc_id,
        sugg_id=sugg_id,
        question=domain_query.question,
        options=final_options,
        status=domain_query.status,
        created_at=domain_query.created_at,
        due_at=domain_query.due_at,
    )
    db.session.add(query_model)
    encounter.status = "queried"
    return query_model


def respond_to_query_record(
    query_model: QueryModel,
    response_text: str,
    clinician_id: str,
    auto_close: bool = False,
) -> QueryModel:
    """Record a clinician's response using routing.Query.answer() (status -> 'answered')."""
    if not isinstance(response_text, str) or not response_text.strip():
        raise InvalidResponseError("Response is required")

    domain_query = _rehydrate_domain_query(query_model)
    cleaned_response = response_text.strip()

    # Validate response against query options (reusing routing.Query.answer)
    domain_query.answer(cleaned_response)
    if auto_close:
        domain_query.close()

    query_model.response = domain_query.response
    query_model.status = domain_query.status
    query_model.clinician_id = str(clinician_id).strip()
    query_model.responded_at = utc_now()

    _sync_after_query_resolved(query_model)

    return query_model


def close_query_record(query_model: QueryModel) -> QueryModel:
    """Close an answered or escalated query using routing.Query.close()."""
    domain_query = _rehydrate_domain_query(query_model)
    domain_query.close()
    query_model.status = domain_query.status
    _sync_after_query_resolved(query_model)
    return query_model


__all__ = [
    "InvalidQueryOptionsError",
    "InvalidResponseError",
    "QueryStatusError",
    "close_query_record",
    "create_query_record",
    "respond_to_query_record",
]
