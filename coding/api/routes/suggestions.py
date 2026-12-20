"""Suggestion generation, retrieval, confidence routing, and coder decision endpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.models.note import NoteModel
from coding.api.models.query import QueryModel, utc_now
from coding.api.models.suggestion import SuggestionModel
from coding.api.services.suggestion_service import (
    NoActiveCodeSetsError,
    generate_and_route_suggestions,
)

suggestions_bp = Blueprint("suggestions", __name__)


@suggestions_bp.route(
    "/api/v1/encounters/<string:enc_id>/suggest",
    methods=["POST"],
)
def generate_suggestions(enc_id: str):
    """Generate code suggestions, route by confidence (>=0.80 pending, <0.80 queried), and persist."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.status == "final":
        return jsonify({"error": "Encounter is already final"}), 409

    notes = (
        db.session.query(NoteModel)
        .filter_by(enc_id=enc_id)
        .all()
    )
    if not notes:
        return jsonify({"error": "No clinical notes found"}), 422

    if encounter.dos is None:
        return jsonify({"error": "Date of service is required"}), 422

    existing_suggestions = (
        db.session.query(SuggestionModel)
        .filter_by(enc_id=enc_id)
        .all()
    )
    existing_keys = {(s.code_set_id, s.code) for s in existing_suggestions}

    try:
        new_suggestions, _new_queries = generate_and_route_suggestions(
            encounter,
            notes,
            existing_keys=existing_keys,
        )
        if new_suggestions:
            db.session.commit()

        all_suggestions = existing_suggestions + new_suggestions
        return jsonify([s.to_dict() for s in all_suggestions]), 200

    except NoActiveCodeSetsError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 422

    except Exception as exc:
        db.session.rollback()
        return jsonify(
            {
                "error": "Failed to generate suggestions",
                "details": str(exc),
            }
        ), 500


@suggestions_bp.route(
    "/api/v1/encounters/<string:enc_id>/suggestions",
    methods=["GET"],
)
def list_encounter_suggestions(enc_id: str):
    """Retrieve all stored suggestions for an encounter, optionally filtered by status."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    query = db.session.query(SuggestionModel).filter_by(enc_id=enc_id)
    status_filter = request.args.get("status")
    if status_filter:
        query = query.filter(SuggestionModel.status == status_filter.strip().lower())

    suggestions = query.order_by(SuggestionModel.confidence.desc()).all()
    return jsonify(
        {
            "enc_id": enc_id,
            "count": len(suggestions),
            "suggestions": [s.to_dict() for s in suggestions],
        }
    ), 200


@suggestions_bp.route(
    "/api/v1/suggestions/decision",
    methods=["POST"],
)
@suggestions_bp.route(
    "/api/v1/suggestions//decision",
    methods=["POST"],
    merge_slashes=False,
)
def missing_suggestion_id_decision():
    """Return a clear error when sugg_id is missing/empty in the request URL."""
    return jsonify(
        {
            "error": (
                "Missing sugg_id in URL path (/api/v1/suggestions/<sugg_id>/decision). "
                "Run Step 4 or Step 5 first and verify {{sugg_id_dx}} / {{sugg_id_px}} is not empty."
            )
        }
    ), 400


@suggestions_bp.route(
    "/api/v1/suggestions/<string:sugg_id>/decision",
    methods=["POST"],
)
def decide_suggestion(sugg_id: str):
    """Accept or reject a pending suggestion."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body is required"}), 422

    decision = data.get("decision")
    coder_id = data.get("coder_id")

    if not isinstance(decision, str) or decision.strip().lower() not in ("accept", "reject"):
        return jsonify({"error": "Decision must be 'accept' or 'reject'"}), 422

    if not isinstance(coder_id, str) or not coder_id.strip():
        return jsonify({"error": "coder_id is required"}), 422

    suggestion = db.session.get(SuggestionModel, sugg_id)
    if suggestion is None:
        return jsonify({"error": "Suggestion not found"}), 404

    encounter = db.session.get(EncounterModel, suggestion.enc_id)
    if encounter is not None and encounter.status == "final":
        return jsonify({"error": "Encounter is already finalised"}), 409

    if suggestion.status == "queried":
        return jsonify(
            {
                "error": (
                    "Suggestion is currently queried; resolve the associated clinician query "
                    "before accepting or rejecting it"
                )
            }
        ), 409

    if suggestion.status != "pending":
        return jsonify({"error": f"Suggestion is not pending (current status: '{suggestion.status}')"}), 409

    normalized_decision = decision.strip().lower()
    suggestion.status = "accepted" if normalized_decision == "accept" else "rejected"
    suggestion.coder_id = coder_id.strip()
    suggestion.decided_at = utc_now()

    # Transition encounter to 'coded' when all suggestions are decided and all queries closed
    if encounter is not None and encounter.status != "final":
        remaining_suggestions = (
            db.session.query(SuggestionModel)
            .filter(
                SuggestionModel.enc_id == encounter.enc_id,
                SuggestionModel.status.in_(("pending", "queried")),
            )
            .count()
        )
        unresolved_queries = (
            db.session.query(QueryModel)
            .filter(
                QueryModel.enc_id == encounter.enc_id,
                QueryModel.status.in_(("open", "escalated")),
            )
            .count()
        )
        if remaining_suggestions == 0 and unresolved_queries == 0:
            encounter.status = "coded"

    db.session.commit()

    payload = suggestion.to_dict()
    payload["encounter_status"] = encounter.status if encounter else None
    return jsonify(payload), 200
