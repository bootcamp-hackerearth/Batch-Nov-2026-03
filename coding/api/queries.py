"""Clinician query workflow endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify

from coding.api.errors import APIError
from coding.api.helpers import require_json
from config import QUERY_DUE_HOURS
from extensions import db
from models import Encounter, Query

queries_bp = Blueprint("queries", __name__, url_prefix="/api/v1")


@queries_bp.post("/encounters/<enc_id>/queries")
def create_query(enc_id: str):
    enc = db.session.get(Encounter, enc_id)
    if enc is None:
        raise APIError(f"Encounter '{enc_id}' not found.", 404)

    data = require_json()
    question = str(data.get("question", "")).strip()
    options = data.get("options")
    if not question:
        raise APIError("Missing required field 'question'.", 400)
    if not isinstance(options, list) or len(options) < 2:
        raise APIError("At least 2 answer options are required.", 422)

    full_options = [str(o) for o in options]
    for extra in ("other", "clinically undetermined"):
        if extra not in full_options:
            full_options.append(extra)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    due_at = now + timedelta(hours=QUERY_DUE_HOURS)
    q = Query(
        enc_id=enc.enc_id,
        question=question,
        options=full_options,
        status="open",
        created_at=now,
        due_at=due_at,
    )
    enc.status = "queried"
    db.session.add(q)
    db.session.commit()
    return jsonify({"query_id": q.query_id, "due_at": q.due_at.isoformat()}), 201


@queries_bp.post("/queries/<query_id>/response")
def answer_query(query_id: str):
    q = db.session.get(Query, query_id)
    if q is None:
        raise APIError(f"Query '{query_id}' not found.", 404)
    if q.status == "closed":
        raise APIError(f"Query '{query_id}' is already closed.", 409)

    data = require_json()
    response_val = data.get("response")
    if not response_val or response_val not in q.options:
        raise APIError("Invalid query response option.", 422)

    q.response = str(response_val)
    q.status = "answered"
    db.session.commit()
    return jsonify({"status": q.status}), 200


@queries_bp.post("/queries/<query_id>/close")
def close_query(query_id: str):
    q = db.session.get(Query, query_id)
    if q is None:
        raise APIError(f"Query '{query_id}' not found.", 404)
    if q.status not in ("answered", "escalated"):
        raise APIError(f"Query '{query_id}' cannot be closed from '{q.status}'.", 409)

    q.status = "closed"
    db.session.commit()
    return jsonify({"status": q.status}), 200
