from datetime import timedelta

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.suggestion import QueryModel, utc_now
from config import QUERY_DUE_HOURS
from coding.routing.escalation import escalate_overdue_queries


query_bp = Blueprint(
    "queries",
    __name__,
    url_prefix="/api/v1"
)


@query_bp.post("/encounters/<enc_id>/queries")
def create_query(enc_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON object required"
        }), 400

    question = data.get("question")
    options = data.get("options")

    if not isinstance(question, str) or not question.strip():
        return jsonify({
            "error": "Question is required"
        }), 422

    if not isinstance(options, list):
        return jsonify({
            "error": "Options must be a list"
        }), 422

    if any(
        not isinstance(option, str) or not option.strip()
        for option in options
    ):
        return jsonify({
            "error": "Options must be non-empty strings"
        }), 422

    options = [option.strip() for option in options]

    if len({option.casefold() for option in options}) < 2:
        return jsonify({
            "error": "At least two distinct options are required"
        }), 422

    try:

        encounter = db.session.execute(
            db.select(EncounterModel)
            .where(EncounterModel.enc_id == enc_id)
            .with_for_update()
        ).scalar_one_or_none()

        if encounter is None:
            return jsonify({
                "error": "Encounter not found"
            }), 404

        if encounter.status == "final":
            return jsonify({
                "error": "Encounter is already finalised"
            }), 409

        created_at = utc_now()

        query = QueryModel(
            enc_id=enc_id,
            question=question.strip(),
            options=options,
            status="open",
            created_at=created_at,
            due_at=created_at + timedelta(
                hours=QUERY_DUE_HOURS
            )
        )

        db.session.add(query)

        encounter.status = "queried"

        db.session.flush()

        result = {
            "query_id": query.query_id,
            "due_at": query.due_at.isoformat() + "Z"
        }

        db.session.commit()

        return jsonify(result), 201

    except SQLAlchemyError:
        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500

@query_bp.post("/queries/<query_id>/response")
def respond_to_query(query_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON object required"
        }), 400

    response = data.get("response")
    clinician_id = data.get("clinician_id")

    if not isinstance(response, str) or not response.strip():
        return jsonify({
            "error": "Response is required"
        }), 422

    if (
        not isinstance(clinician_id, str)
        or not clinician_id.strip()
        or len(clinician_id.strip()) > 100
    ):
        return jsonify({
            "error": "Valid clinician_id is required"
        }), 422

    try:

        query = db.session.get(QueryModel, query_id)

        if query is None:
            return jsonify({
                "error": "Query not found"
            }), 404

        encounter = db.session.execute(
            db.select(EncounterModel)
            .where(EncounterModel.enc_id == query.enc_id)
            .with_for_update()
        ).scalar_one()

        db.session.refresh(query, with_for_update=True)

        if encounter.status == "final":
            return jsonify({
                "error": "Encounter is already finalised"
            }), 409

        if query.status not in ("open", "escalated"):
            return jsonify({
                "error": "Query is not awaiting a response"
            }), 409

        response = response.strip()

        if response not in query.options:
            return jsonify({
                "error": "Response must match a query option"
            }), 422

        query.response = response
        query.clinician_id = clinician_id.strip()
        query.responded_at = utc_now()
        query.status = "answered"

        if query.suggestion is not None:

            if query.suggestion.enc_id != query.enc_id:
                db.session.rollback()

                return jsonify({
                    "error": "Invalid suggestion link"
                }), 409

            if query.suggestion.status == "queried":
                query.suggestion.status = "pending"

        db.session.flush()

        unresolved_queries = db.session.execute(
            db.select(QueryModel.query_id)
            .where(
                QueryModel.enc_id == encounter.enc_id,
                QueryModel.status.in_(["open", "escalated"])
            )
        ).first()

        encounter.status = (
            "queried"
            if unresolved_queries
            else "suggested"
        )

        db.session.commit()

        return jsonify({
            "status": "answered"
        }), 200

    except SQLAlchemyError:
        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500


@query_bp.post("/queries/escalate")
def escalate_queries():

    try:

        escalated_ids = escalate_overdue_queries()

        result = {
            "escalated_count": len(escalated_ids),
            "escalated_query_ids": escalated_ids,
            "notifications_queued": len(escalated_ids)
        }

        db.session.commit()

        return jsonify(result), 200

    except SQLAlchemyError:

        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500


@query_bp.get("/advisor/notifications")
def advisor_notifications():

    status = request.args.get("status", "pending")

    if status not in ("pending", "delivered", "all"):

        return jsonify({
            "error": "Invalid notification status"
        }), 422

    try:

        statement = db.select(QueryModel).where(
            QueryModel.advisor_notification_status.is_not(None)
        )

        if status != "all":

            statement = statement.where(
                QueryModel.advisor_notification_status == status
            )

        statement = statement.order_by(
            QueryModel.escalated_at,
            QueryModel.query_id
        )

        queries = db.session.execute(
            statement
        ).scalars().all()

        result = []

        for query in queries:

            result.append({
                "query_id": query.query_id,
                "enc_id": query.enc_id,
                "query_status": query.status,
                "notification_status":
                    query.advisor_notification_status,
                "due_at":
                    query.due_at.isoformat() + "Z",
                "escalated_at":
                    query.escalated_at.isoformat() + "Z"
                    if query.escalated_at else None,
                "advisor_notified_at":
                    query.advisor_notified_at.isoformat() + "Z"
                    if query.advisor_notified_at else None,
                "requires_action":
                    query.status == "escalated"
            })

        return jsonify(result), 200

    except SQLAlchemyError:

        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500


@query_bp.post("/advisor/notifications/<query_id>/acknowledge")
def acknowledge_notification(query_id):

    try:

        query = db.session.execute(
            db.select(QueryModel)
            .where(QueryModel.query_id == query_id)
            .with_for_update()
        ).scalar_one_or_none()

        if query is None:

            return jsonify({
                "error": "Query not found"
            }), 404

        if (
            query.escalated_at is None
            or query.advisor_notification_status is None
        ):

            return jsonify({
                "error": "No escalation notification exists"
            }), 422

        if query.advisor_notification_status == "pending":

            acknowledged_at = utc_now()

            if acknowledged_at < query.escalated_at:

                return jsonify({
                    "error": "Invalid acknowledgment timestamp"
                }), 409

            query.advisor_notification_status = "delivered"
            query.advisor_notified_at = acknowledged_at

        result = {
            "query_id": query.query_id,
            "notification_status":
                query.advisor_notification_status,
            "advisor_notified_at":
                query.advisor_notified_at.isoformat() + "Z"
        }

        db.session.commit()

        return jsonify(result), 200

    except SQLAlchemyError:

        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500
