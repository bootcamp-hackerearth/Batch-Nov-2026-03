import time
import click
from coding.workflow import update_encounter_status
from datetime import datetime, timedelta, timezone
from flask import Blueprint, jsonify, request
from extensions import db
from config import QUERY_DUE_HOURS
from coding.models import Encounter, Query


query_bp = Blueprint(
    "queries",
    __name__,
    url_prefix="/api/v1"
)


@query_bp.post("/encounters/<enc_id>/queries")
def create_query(enc_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    encounter = db.session.get(Encounter, enc_id)

    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.status in ["final", "grouped"]:
        return jsonify({"error": "Encounter already finalised"}), 409

    question = data.get("question")
    options = data.get("options")

    if not isinstance(question, str) or not question.strip():
        return jsonify({"error": "Question is required"}), 422

    if (
        not isinstance(options, list)
        or len(options) < 2
        or any(
            not isinstance(option, str) or not option.strip()
            for option in options
        )
    ):
        return jsonify({"error": "At least two valid options are required"}), 422

    try:
        created_at = datetime.now(timezone.utc).replace(tzinfo=None)

        query = Query(
            enc_id=enc_id,
            question=question,
            options=options,
            status="open",
            created_at=created_at,
            due_at=created_at + timedelta(hours=QUERY_DUE_HOURS)
        )

        db.session.add(query)
        encounter.status = "queried"
        db.session.commit()

        return jsonify({
            "query_id": query.query_id,
            "due_at": query.due_at.isoformat() + "Z"
        }), 201

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to create query"}), 500

@query_bp.post("/queries/<query_id>/response")
def respond_to_query(query_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    query = db.session.get(Query, query_id)

    if query is None:
        return jsonify({"error": "Query not found"}), 404

    if query.status != "open":
        return jsonify({"error": "Query is not open"}), 409

    response = data.get("response")
    clinician_id = data.get("clinician_id")

    if not isinstance(clinician_id, str) or not clinician_id.strip():
        return jsonify({"error": "Clinician ID is required"}), 422

    if response not in query.options:
        return jsonify({"error": "Invalid response option"}), 422

    try:
        query.response = response
        query.status = "answered"

        db.session.commit()

        return jsonify({"status": query.status}), 200

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to save response"}), 500

@query_bp.post("/queries/<query_id>/close")
def close_query(query_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    query = db.session.get(Query, query_id)

    if query is None:
        return jsonify({"error": "Query not found"}), 404

    if query.status not in ["answered", "escalated"]:
        return jsonify({"error": "Query cannot be closed"}), 409

    reviewer_id = data.get("reviewer_id")
    reviewer_role = data.get("reviewer_role")

    if not isinstance(reviewer_id, str) or not reviewer_id.strip():
        return jsonify({"error": "Reviewer ID is required"}), 422

    required_role = (
        "coder" if query.status == "answered"
        else "physician_advisor"
    )

    if reviewer_role != required_role:
        return jsonify({"error": "Invalid reviewer role"}), 422

    try:
        query.status = "closed"

        encounter_status = update_encounter_status(query.enc_id)

        unresolved = Query.query.filter(
            Query.enc_id == query.enc_id,
            Query.status != "closed"
        ).count()

        db.session.commit()

        return jsonify({
            "status": query.status,
            "encounter_status": encounter_status,
            "unresolved_queries": unresolved
        }), 200

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to close query"}), 500

def process_overdue_queries():
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    try:
        overdue_queries = Query.query.filter(
            Query.status == "open",
            Query.due_at <= now
        ).with_for_update().all()

        escalated_ids = []

        for query in overdue_queries:
            query.status = "escalated"
            query.escalated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            escalated_ids.append(query.query_id)

        db.session.commit()

        return escalated_ids

    except Exception:
        db.session.rollback()
        raise


@query_bp.post("/queries/escalate")
def escalate_queries():
    try:
        escalated_ids = process_overdue_queries()

        return jsonify({
            "escalated_count": len(escalated_ids),
            "query_ids": escalated_ids
        }), 200

    except Exception:
        return jsonify({"error": "Query escalation failed"}), 500



def watch_queries():
    click.echo("Automatic query escalation started")

    while True:
        try:
            escalated_ids = process_overdue_queries()
            click.echo(f"Checked {datetime.now(timezone.utc).isoformat(timespec='seconds')} | Escalated queries: {len(escalated_ids)}")

        except Exception:
            click.echo("Unable to process overdue queries")

        finally:
            db.session.remove()

        time.sleep(60)