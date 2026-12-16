
from flask import Blueprint, request, jsonify
from sqlalchemy import func

from coding.api.extensions import db
from coding.api.models import (
    EncounterModel,
    SuggestionModel,
    QueryModel,
)

worklist_bp = Blueprint("worklist", __name__)


@worklist_bp.route("/api/v1/worklist", methods=["GET"])
def get_worklist():

    status = request.args.get("status", "pending")

    # Count suggestions for each encounter with the requested status
    suggestion_counts = (
        db.session.query(
            SuggestionModel.enc_id.label("enc_id"),
            func.count(SuggestionModel.sugg_id).label("suggestion_count")
        )
        .filter(SuggestionModel.status == status)
        .group_by(SuggestionModel.enc_id)
        .subquery()
    )

    # Count open queries for each encounter
    query_counts = (
        db.session.query(
            QueryModel.enc_id.label("enc_id"),
            func.count(QueryModel.query_id).label("open_queries")
        )
        .filter(QueryModel.status == "open")
        .group_by(QueryModel.enc_id)
        .subquery()
    )

    # Retrieve encounters with matching suggestions
    results = (
        db.session.query(
            EncounterModel.enc_id,
            suggestion_counts.c.suggestion_count,
            func.coalesce(query_counts.c.open_queries, 0).label("open_queries")
        )
        .join(
            suggestion_counts,
            EncounterModel.enc_id == suggestion_counts.c.enc_id
        )
        .outerjoin(
            query_counts,
            EncounterModel.enc_id == query_counts.c.enc_id
        )
        .all()
    )

    worklist = [
        {
            "enc_id": row.enc_id,
            "suggestion_count": row.suggestion_count,
            "open_queries": row.open_queries
        }
        for row in results
    ]

    return jsonify(worklist), 200
