from flask import Blueprint, jsonify, request
from sqlalchemy import func
from ..extensions import db
from ..models import EncounterModel, SuggestionModel, QueryModel

bp = Blueprint("worklist", __name__)


@bp.get("/worklist")
def worklist():
    pending = (
        db.session.query(
            SuggestionModel.enc_id, func.count(SuggestionModel.sugg_id).label("n")
        )
        .filter_by(status="pending")
        .group_by(SuggestionModel.enc_id)
        .subquery()
    )
    queries = (
        db.session.query(QueryModel.enc_id, func.count(QueryModel.query_id).label("n"))
        .filter(QueryModel.status.in_(["open", "escalated"]))
        .group_by(QueryModel.enc_id)
        .subquery()
    )
    q = (
        db.session.query(
            EncounterModel, func.coalesce(pending.c.n, 0), func.coalesce(queries.c.n, 0)
        )
        .outerjoin(pending, pending.c.enc_id == EncounterModel.enc_id)
        .outerjoin(queries, queries.c.enc_id == EncounterModel.enc_id)
    )
    if request.args.get("status"):
        q = q.filter(EncounterModel.status == request.args["status"])
    return jsonify(
        [
            dict(**e.to_dict(), pending_suggestions=p, open_queries=o)
            for e, p, o in q.all()
        ]
    )
