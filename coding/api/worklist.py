"""Coder worklist endpoint."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from sqlalchemy import case, func

from extensions import db
from models import Encounter, Query, Suggestion

worklist_bp = Blueprint("worklist", __name__, url_prefix="/api/v1")


@worklist_bp.get("/worklist")
def get_worklist():
    status_filter = request.args.get("status")
    sugg_sub = (
        db.session.query(
            Suggestion.enc_id.label("enc_id"),
            func.count(
                case((Suggestion.status == "pending", Suggestion.sugg_id), else_=None)
            ).label("suggestion_count"),
        )
        .group_by(Suggestion.enc_id)
        .subquery()
    )
    query_sub = (
        db.session.query(
            Query.enc_id.label("enc_id"),
            func.count(
                case(
                    (Query.status.in_(("open", "escalated")), Query.query_id),
                    else_=None,
                )
            ).label("open_queries"),
        )
        .group_by(Query.enc_id)
        .subquery()
    )

    q = (
        db.session.query(
            Encounter,
            func.coalesce(sugg_sub.c.suggestion_count, 0),
            func.coalesce(query_sub.c.open_queries, 0),
        )
        .outerjoin(sugg_sub, Encounter.enc_id == sugg_sub.c.enc_id)
        .outerjoin(query_sub, Encounter.enc_id == query_sub.c.enc_id)
    )
    if status_filter:
        q = q.filter(Encounter.status == status_filter)

    results = [
        {
            **enc.to_dict(),
            "suggestion_count": int(s_cnt),
            "open_queries": int(q_cnt),
        }
        for enc, s_cnt, q_cnt in q.all()
    ]
    return jsonify(results), 200
