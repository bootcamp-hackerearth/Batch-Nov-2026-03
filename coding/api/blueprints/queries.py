"""HTTP endpoints for clinician query creation and response workflows."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4
from flask import Blueprint, jsonify, request
from flask.typing import ResponseReturnValue
from ..extensions import db
from ..models import EncounterModel, QueryModel, SuggestionModel
from ..services.workflow import refresh_encounter_status

bp = Blueprint("queries", __name__)


@bp.post("/encounters/<enc_id>/queries")
def add_query(enc_id: str) -> ResponseReturnValue:
    """Create a query for an encounter with a 48-hour response deadline.

    Args:
        enc_id: Encounter identifier that needs clarification.
    """
    e = db.session.get(EncounterModel, enc_id)
    if e is None:
        return jsonify(error="Encounter not found"), 404
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return jsonify(error="JSON object required"), 400
    opts = d.get("options")
    if not isinstance(opts, list) or any(
        not isinstance(option, str) or not option.strip() for option in opts
    ):
        return jsonify(error="options must be a list of strings"), 400
    if len(opts) < 2:
        return jsonify(error="At least two options are required"), 422
    if not isinstance(d.get("question"), str) or not d["question"].strip():
        return jsonify(error="question is required"), 400
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    q = QueryModel(
        query_id=str(uuid4()),
        enc_id=enc_id,
        question=d.get("question", ""),
        options=list(dict.fromkeys(opts + ["other", "clinically undetermined"])),
        created_at=now,
        due_at=now + timedelta(hours=48),
        status="open",
    )
    db.session.add(q)
    e.status = "queried"
    db.session.commit()
    return jsonify(q.to_dict()), 201


@bp.post("/queries/<query_id>/response")
def respond(query_id: str) -> ResponseReturnValue:
    """Record a response that matches one of the query's options.

    Args:
        query_id: Query identifier to answer.
    """
    q = db.session.get(QueryModel, query_id)
    if q is None:
        return jsonify(error="Query not found"), 404
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return jsonify(error="JSON object required"), 400
    if q.status == "closed":
        return jsonify(error="Query is closed"), 409
    if d.get("response") not in q.options:
        return jsonify(error="Response must match an option"), 422
    q.response = d["response"]
    q.status = "answered"
    db.session.commit()
    return jsonify(q.to_dict())


@bp.post("/queries/<query_id>/escalate")
def escalate(query_id: str) -> ResponseReturnValue:
    """Escalate an open query after its response deadline has passed.

    Args:
        query_id: Overdue query identifier to escalate.
    """
    q = db.session.get(QueryModel, query_id)
    if q is None:
        return jsonify(error="Query not found"), 404
    if q.status != "open":
        return (
            jsonify(
                error=f"Only open queries can be escalated (current status: {q.status})"
            ),
            409,
        )
    if datetime.now(timezone.utc).replace(tzinfo=None) < q.due_at:
        return jsonify(error="Query is not due"), 409
    q.status = "escalated"
    refresh_encounter_status(q.encounter)
    db.session.commit()
    return jsonify(advisor_notified=True, query=q.to_dict())


@bp.post("/queries/<query_id>/close")
def close(query_id: str) -> ResponseReturnValue:
    """Close an answered or escalated query and refresh encounter status.

    Args:
        query_id: Answered or escalated query identifier to close.
    """
    q = db.session.get(QueryModel, query_id)
    if q is None:
        return jsonify(error="Query not found"), 404
    if q.status not in ("answered", "escalated"):
        return jsonify(error="Query cannot be closed"), 409
    q.status = "closed"
    if q.sugg_id:
        suggestion = db.session.get(SuggestionModel, q.sugg_id)
        if suggestion is not None and suggestion.status == "queried":
            # Clinical clarification is complete; coder review is still required.
            suggestion.status = "pending"
    refresh_encounter_status(q.encounter)
    db.session.commit()
    return jsonify(q.to_dict())
