from flask import Blueprint, jsonify, request
from sqlalchemy import func
from extensions import db
from coding.models import Encounter, Suggestion, Query


worklist_bp = Blueprint(
    "worklist",
    __name__,
    url_prefix="/api/v1"
)


@worklist_bp.get("/worklist")
def get_worklist():
    status = request.args.get("status", "pending")

    if status not in [
        "pending", "queried", "accepted", "rejected"
    ]:
        return jsonify({"error": "Invalid status"}), 422

    suggestion_counts = (
        db.session.query(
            Suggestion.enc_id,
            func.count(Suggestion.sugg_id).label("total")
        )
        .filter(Suggestion.status == status)
        .group_by(Suggestion.enc_id)
        .subquery()
    )

    query_counts = (
        db.session.query(
            Query.enc_id,
            func.count(Query.query_id).label("total")
        )
        .filter(Query.status == "open")
        .group_by(Query.enc_id)
        .subquery()
    )

    rows = (
        db.session.query(
            Encounter.enc_id,
            suggestion_counts.c.total,
            func.coalesce(query_counts.c.total, 0)
        )
        .join(
            suggestion_counts,
            Encounter.enc_id == suggestion_counts.c.enc_id
        )
        .outerjoin(
            query_counts,
            Encounter.enc_id == query_counts.c.enc_id
        )
        .filter(Encounter.status != "final")
        .all()
    )

    return jsonify([
        {
            "enc_id": row[0],
            "suggestion_count": row[1],
            "open_queries": row[2]
        }
        for row in rows
    ]), 200