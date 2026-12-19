"""Clinician query creation, retrieval, response, and close endpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.models.query import QueryModel
from coding.api.models.suggestion import SuggestionModel
from coding.api.services.query_service import (
    InvalidQueryOptionsError,
    InvalidResponseError,
    QueryStatusError,
    close_query_record,
    create_query_record,
    respond_to_query_record,
)

queries_bp = Blueprint("queries", __name__)


@queries_bp.route(
    "/api/v1/encounters/<string:enc_id>/queries",
    methods=["POST"],
)
def create_query(enc_id: str):
    """Create a clinician clarification query for an encounter."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body is required"}), 422

    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.status == "final":
        return jsonify({"error": "Cannot create a query on a finalised encounter"}), 409

    question = data.get("question")
    options = data.get("options")
    sugg_id = data.get("sugg_id")

    if sugg_id is not None:
        suggestion = db.session.get(SuggestionModel, str(sugg_id))
        if suggestion is None:
            return jsonify({"error": "Referenced suggestion not found"}), 404
        if suggestion.enc_id != enc_id:
            return jsonify({"error": "Referenced suggestion does not belong to this encounter"}), 422

    try:
        query_model = create_query_record(
            encounter=encounter,
            question=question,
            options=options,
            sugg_id=str(sugg_id) if sugg_id is not None else None,
        )
        db.session.commit()

        payload = query_model.to_dict()
        payload["encounter_status"] = encounter.status
        return jsonify(payload), 201

    except InvalidQueryOptionsError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 422

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to create query"}), 500


@queries_bp.route(
    "/api/v1/encounters/<string:enc_id>/queries",
    methods=["GET"],
)
def list_encounter_queries(enc_id: str):
    """Retrieve all queries for an encounter, optionally filtered by status."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    query = db.session.query(QueryModel).filter_by(enc_id=enc_id)
    status_filter = request.args.get("status")
    if status_filter:
        query = query.filter(QueryModel.status == status_filter.strip().lower())

    queries = query.order_by(QueryModel.created_at.asc()).all()
    return jsonify(
        {
            "enc_id": enc_id,
            "count": len(queries),
            "queries": [q.to_dict() for q in queries],
        }
    ), 200


@queries_bp.route(
    "/api/v1/queries/<string:query_id>",
    methods=["GET"],
)
def get_query(query_id: str):
    """Retrieve a single query by its ID."""
    query_model = db.session.get(QueryModel, query_id)
    if query_model is None:
        return jsonify({"error": "Query not found"}), 404

    return jsonify(query_model.to_dict()), 200


@queries_bp.route(
    "/api/v1/queries/<string:query_id>/response",
    methods=["POST"],
)
def submit_query_response(query_id: str):
    """Record a clinician response to an open query (closes query by default)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body is required"}), 422

    response_text = data.get("response")
    clinician_id = data.get("clinician_id")
    auto_close = data.get("close", False)

    if not isinstance(response_text, str) or not response_text.strip():
        return jsonify({"error": "Response is required"}), 422

    if not isinstance(clinician_id, str) or not clinician_id.strip():
        return jsonify({"error": "Clinician ID is required"}), 422

    if not isinstance(auto_close, bool):
        return jsonify({"error": "'close' must be a boolean"}), 422

    query_model = db.session.get(QueryModel, query_id)
    if query_model is None:
        return jsonify({"error": "Query not found"}), 404

    try:
        respond_to_query_record(
            query_model=query_model,
            response_text=response_text,
            clinician_id=clinician_id,
            auto_close=auto_close,
        )
        db.session.commit()

        encounter = db.session.get(EncounterModel, query_model.enc_id)
        linked_sugg = (
            db.session.get(SuggestionModel, query_model.sugg_id)
            if query_model.sugg_id
            else None
        )
        payload = query_model.to_dict()
        payload["encounter_status"] = encounter.status if encounter else None
        payload["linked_suggestion_status"] = linked_sugg.status if linked_sugg else None
        return jsonify(payload), 200

    except QueryStatusError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 409

    except InvalidResponseError as exc:
        db.session.rollback()
        return jsonify(
            {
                "error": str(exc),
                "allowed_options": query_model.options,
            }
        ), 422

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to submit query response"}), 500


@queries_bp.route(
    "/api/v1/queries/<string:query_id>/close",
    methods=["POST"],
)
def close_query(query_id: str):
    """Explicitly close an answered or escalated query."""
    query_model = db.session.get(QueryModel, query_id)
    if query_model is None:
        return jsonify({"error": "Query not found"}), 404

    try:
        close_query_record(query_model)
        db.session.commit()

        encounter = db.session.get(EncounterModel, query_model.enc_id)
        linked_sugg = (
            db.session.get(SuggestionModel, query_model.sugg_id)
            if query_model.sugg_id
            else None
        )
        payload = query_model.to_dict()
        payload["encounter_status"] = encounter.status if encounter else None
        payload["linked_suggestion_status"] = linked_sugg.status if linked_sugg else None
        return jsonify(payload), 200

    except QueryStatusError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 409

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to close query"}), 500
