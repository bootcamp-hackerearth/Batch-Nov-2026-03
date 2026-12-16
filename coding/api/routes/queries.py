
from datetime import datetime, timedelta, timezone

from flask import Blueprint, request, jsonify

from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.models.query import QueryModel

queries_bp = Blueprint("queries", __name__)


@queries_bp.route(
    "/api/v1/encounters/<string:enc_id>/queries",
    methods=["POST"]
)
def create_query(enc_id):

    data = request.get_json()

    if not data:
        return jsonify({"error": "Request body is required"}), 422

    question = data.get("question")
    options = data.get("options")

    # Validate question
    if not isinstance(question, str) or not question.strip():
        return jsonify({"error": "Question is required"}), 422

    # Validate options
    if not isinstance(options, list) or len(options) < 2:
        return jsonify({
            "error": "At least two options are required"
        }), 422

    # Check encounter
    encounter = db.session.get(EncounterModel, enc_id)

    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    # Set query due date (24 hours from creation)
    due_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=24)

    query = QueryModel(
        enc_id=enc_id,
        question=question.strip(),
        options=options,
        due_at=due_at
    )

    try:
        db.session.add(query)
        db.session.commit()

        return jsonify({
            "query_id": query.query_id,
            "due_at": query.due_at.isoformat()
        }), 201

    except Exception:
        db.session.rollback()
        return jsonify({
            "error": "Failed to create query"
        }), 500


@queries_bp.route("/api/v1/queries/<string:query_id>/response", methods=["POST"])
def submit_query_response(query_id):
    data = request.get_json()

    if not data:
        return jsonify({"error": "Request body is required"}), 422

    response_text = data.get("response")
    clinician_id = data.get("clinician_id")

    if not isinstance(response_text, str) or not response_text.strip():
        return jsonify({"error": "Response is required"}), 422

    if not clinician_id:
        return jsonify({"error": "Clinician ID is required"}), 422

    query = db.session.get(QueryModel, query_id)

    if query is None:
        return jsonify({"error": "Query not found"}), 404

    if query.status != "open":
        return jsonify({"error": "Query is already closed"}), 409

    try:
        query.response = response_text.strip()
        query.status = "answered"

        db.session.commit()

        return jsonify({"status": "answered"}), 200

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to submit query response"}), 500
