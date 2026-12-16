
from flask import Blueprint, jsonify, request
from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.models.note import NoteModel
from coding.api.models.suggestion import SuggestionModel
from coding.api.services.suggestion_service import (
    generate_suggestions_for_encounter,
)

suggestions_bp = Blueprint("suggestions", __name__)


@suggestions_bp.route(
    "/api/v1/encounters/<string:enc_id>/suggest",
    methods=["POST"],
)
def generate_suggestions(enc_id):

    # 1. Find the encounter
    encounter = db.session.get(EncounterModel, enc_id)

    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    # 2. Check whether the encounter is already final
    if encounter.status == "final":
        return jsonify({"error": "Encounter is already final"}), 409

    # 3. Retrieve the clinical notes
    notes = NoteModel.query.filter_by(enc_id=enc_id).all()

    if not notes:
        return jsonify({"error": "No clinical notes found"}), 422

    if encounter.dos is None:
        return jsonify({"error": "Date of service is required"}), 422

    # 4. Avoid generating duplicate suggestions
    existing = SuggestionModel.query.filter_by(enc_id=enc_id).all()

    if existing:
        return jsonify({
            "message": "Suggestions have already been generated",
            "suggestions": [
                {
                    "sugg_id": item.sugg_id,
                    "code": item.code,
                    "code_set_id": item.code_set_id,
                    "type": item.type,
                    "confidence": float(item.confidence),
                    "evidence_note_id": item.evidence_note_id,
                    "evidence_sentence_no": item.evidence_sentence_no,
                    "evidence_text": item.evidence_text,
                    "status": item.status,
                }
                for item in existing
            ],
        }), 200

    try:
        # 5. Generate suggestions using the existing CLI logic
        generated = generate_suggestions_for_encounter(
            encounter,
            notes,
        )

        # 6. Save suggestions in MySQL
        saved_suggestions = []

        for item in generated:
            suggestion = SuggestionModel(
                sugg_id=item.sugg_id,
                enc_id=item.enc_id,
                code=item.code,
                code_set_id=item.code_set_id,
                type="dx" if item.code_type == "ICD-10-CM" else "px",
                confidence=item.confidence,
                evidence_note_id=item.evidence_note_id,
                evidence_sentence_no=item.evidence_sentence_no,
                evidence_text=item.evidence_text,
                status=item.status,
            )

            db.session.add(suggestion)
            saved_suggestions.append(suggestion)

        db.session.commit()

        # 7. Return the generated suggestions
        return jsonify({
            "message": "Suggestions generated successfully",
            "suggestions": [
                {
                    "sugg_id": item.sugg_id,
                    "code": item.code,
                    "code_set_id": item.code_set_id,
                    "type": item.type,
                    "confidence": float(item.confidence),
                    "evidence_note_id": item.evidence_note_id,
                    "evidence_sentence_no": item.evidence_sentence_no,
                    "evidence_text": item.evidence_text,
                    "status": item.status,
                }
                for item in saved_suggestions
            ],
        }), 200

    except Exception as error:
        db.session.rollback()
        return jsonify({
            "error": "Failed to generate suggestions",
            "details": str(error),
        }), 500



@suggestions_bp.route(
    "/api/v1/suggestions/<string:sugg_id>/decision",
    methods=["POST"]
)
def decide_suggestion(sugg_id):

    data = request.get_json()

    if not data:
        return jsonify({"error": "Request body is required"}), 422

    decision = data.get("decision")
    coder_id = data.get("coder_id")

    # Validate decision
    if decision not in ["accept", "reject"]:
        return jsonify({
            "error": "Decision must be 'accept' or 'reject'"
        }), 422

    # Validate coder ID
    if not coder_id:
        return jsonify({"error": "coder_id is required"}), 422

    # Find suggestion
    suggestion = db.session.get(SuggestionModel, sugg_id)

    if suggestion is None:
        return jsonify({"error": "Suggestion not found"}), 404

    # Check suggestion status
    if suggestion.status != "pending":
        return jsonify({
            "error": "Suggestion is not pending"
        }), 409

    # Update suggestion status
    if decision == "accept":
        suggestion.status = "accepted"
    else:
        suggestion.status = "rejected"

    db.session.commit()

    return jsonify({
        "status": suggestion.status
    }), 200

