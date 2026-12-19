"""Coder worklist endpoint."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from sqlalchemy import func

from coding.api.extensions import db
from coding.api.models import (
    EncounterModel,
    QueryModel,
    SuggestionModel,
)

worklist_bp = Blueprint("worklist", __name__)


@worklist_bp.route("/api/v1/worklist", methods=["GET"])
def get_worklist():
    """Return encounters with suggestions matching the requested status (default: pending)."""
    status = request.args.get("status", "pending").strip().lower()

    suggestion_counts = (
        db.session.query(
            SuggestionModel.enc_id.label("enc_id"),
            func.count(SuggestionModel.sugg_id).label("suggestion_count"),
        )
        .filter(SuggestionModel.status == status)
        .group_by(SuggestionModel.enc_id)
        .subquery()
    )

    query_counts = (
        db.session.query(
            QueryModel.enc_id.label("enc_id"),
            func.count(QueryModel.query_id).label("open_queries"),
        )
        .filter(QueryModel.status.in_(("open", "escalated")))
        .group_by(QueryModel.enc_id)
        .subquery()
    )

    results = (
        db.session.query(
            EncounterModel.enc_id,
            EncounterModel.patient_ref,
            EncounterModel.status.label("encounter_status"),
            suggestion_counts.c.suggestion_count,
            func.coalesce(query_counts.c.open_queries, 0).label("open_queries"),
        )
        .join(
            suggestion_counts,
            EncounterModel.enc_id == suggestion_counts.c.enc_id,
        )
        .outerjoin(
            query_counts,
            EncounterModel.enc_id == query_counts.c.enc_id,
        )
        .all()
    )

    worklist = [
        {
            "enc_id": row.enc_id,
            "patient_ref": row.patient_ref,
            "encounter_status": row.encounter_status,
            "suggestion_count": row.suggestion_count,
            "open_queries": row.open_queries,
        }
        for row in results
    ]

    return jsonify(worklist), 200
