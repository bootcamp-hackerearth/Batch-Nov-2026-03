from flask import Blueprint, jsonify, request
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.suggestion import SuggestionModel, QueryModel


worklist_bp = Blueprint(
    "worklist",
    __name__,
    url_prefix="/api/v1"
)


@worklist_bp.get("/worklist")
def get_worklist():

    status = request.args.get("status", "pending")

    valid_statuses = (
        "pending",
        "accepted",
        "rejected",
        "queried",
    )

    if status not in valid_statuses:
        return jsonify({
            "error": "Invalid suggestion status"
        }), 422

    try:

        suggestion_counts = (
            db.select(
                SuggestionModel.enc_id,
                func.count(
                    SuggestionModel.sugg_id
                ).label("suggestion_count")
            )
            .where(SuggestionModel.status == status)
            .group_by(SuggestionModel.enc_id)
            .subquery()
        )

        query_counts = (
            db.select(
                QueryModel.enc_id,
                func.count(
                    QueryModel.query_id
                ).label("open_queries")
            )
            .where(QueryModel.status == "open")
            .group_by(QueryModel.enc_id)
            .subquery()
        )

        statement = (
            db.select(
                EncounterModel.enc_id,
                suggestion_counts.c.suggestion_count,
                func.coalesce(
                    query_counts.c.open_queries, 0
                ).label("open_queries")
            )
            .join(
                suggestion_counts,
                EncounterModel.enc_id
                == suggestion_counts.c.enc_id
            )
            .outerjoin(
                query_counts,
                EncounterModel.enc_id
                == query_counts.c.enc_id
            )
            .where(EncounterModel.status != "final")
            .order_by(EncounterModel.enc_id)
        )

        rows = db.session.execute(statement).all()

        result = [
            {
                "enc_id": row.enc_id,
                "suggestion_count": row.suggestion_count,
                "open_queries": row.open_queries,
            }
            for row in rows
        ]

        return jsonify(result), 200

    except SQLAlchemyError:
        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500