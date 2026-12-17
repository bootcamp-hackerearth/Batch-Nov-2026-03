from flask import Blueprint, jsonify, request
from datetime import datetime, timezone
from sqlalchemy.exc import SQLAlchemyError

from coding.extensions import db
from coding.audit.service import capture_initial_drg
from coding.models.encounter import EncounterModel
from coding.models.suggestion import SuggestionModel, QueryModel

from coding.reference.repository import (
    get_active_code_sets,
    find_valid_code,
    find_related_codes,
)

from coding.suggest.classifier import CodeSuggestionClassifier
from coding.suggest.evidence import EvidenceProcessor
from coding.suggest.rules import generate_rule_candidates
from coding.suggest.sentences import split_sentences
from coding.routing.confidence import check_confidence


suggestion_bp = Blueprint(
    "suggestions",
    __name__,
    url_prefix="/api/v1"
)


def serialize_suggestion(suggestion):
    return {
        "sugg_id": suggestion.sugg_id,
        "enc_id": suggestion.enc_id,
        "code": suggestion.code,
        "code_set_id": suggestion.code_set_id,
        "type": suggestion.type,
        "confidence": float(suggestion.confidence),
        "evidence_note_id": suggestion.evidence_note_id,
        "evidence_sentence_no": suggestion.evidence_sentence_no,
        "evidence_text": suggestion.evidence_text,
        "status": suggestion.status,
    }


@suggestion_bp.post("/encounters/<enc_id>/suggest")
def generate_suggestions(enc_id):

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

        # Prevent duplicate suggestions and queries.
        existing = db.session.execute(
            db.select(SuggestionModel).where(
                SuggestionModel.enc_id == enc_id
            )
        ).scalars().all()

        if existing:
            return jsonify([
                serialize_suggestion(item)
                for item in existing
            ]), 200

        if not encounter.notes:
            return jsonify({
                "error": "Clinical notes are required"
            }), 422

        # Select the appropriate reference date.
        reference_date = (
            encounter.discharge_date
            if encounter.setting == "inpatient"
            else encounter.dos
        )

        if reference_date is None:
            return jsonify({
                "error": "Reference date is missing"
            }), 422

        code_sets = get_active_code_sets(reference_date)

        if not code_sets:
            return jsonify({
                "error": "No valid reference code sets found"
            }), 422

        classifier = CodeSuggestionClassifier()
        evidence_processor = EvidenceProcessor()

        best_suggestions = {}

        # Generate suggestions from clinical notes.
        for note in encounter.notes:

            sentences = split_sentences(note.text)

            candidates = generate_rule_candidates(
                sentences=sentences,
                code_sets=code_sets,
                dos=reference_date,
            )

            scored_candidates = (
                classifier.score_candidates(candidates)
            )

            suggestions = (
                evidence_processor.generate_suggestions(
                    candidates=scored_candidates,
                    enc_id=encounter.enc_id,
                    evidence_note_id=note.note_id,
                    sentences=sentences,
                )
            )

            for item in suggestions:

                key = (
                    item["code_set_id"],
                    item["code"]
                )

                previous = best_suggestions.get(key)

                if (
                    previous is None
                    or item["confidence"] > previous["confidence"]
                ):
                    best_suggestions[key] = item

        saved_suggestions = []
        has_queries = False

        # Validate, route and store suggestions.
        for item in best_suggestions.values():

            valid_code = find_valid_code(
                item["code_set_id"],
                item["code"]
            )

            if valid_code is None:
                continue

            if (
                not item["evidence_text"].strip()
                or item["evidence_sentence_no"] < 1
            ):
                continue

            status = check_confidence(
                float(item["confidence"])
            )

            item["status"] = status

            suggestion = SuggestionModel(**item)

            db.session.add(suggestion)
            saved_suggestions.append(suggestion)

            # Low-confidence suggestions require clarification.
            if status == "queried":

                alternatives = find_related_codes(
                    item["code_set_id"],
                    item["code"]
                )

                options = list(dict.fromkeys(
                    [item["code"]]
                    + alternatives
                    + ["other", "clinically undetermined"]
                ))

                query = QueryModel(
                    enc_id=encounter.enc_id,
                    suggestion=suggestion,
                    question=(
                        "Please clarify the clinical finding "
                        f"associated with suggested code "
                        f"{item['code']}."
                    ),
                    options=options,
                    status="open",
                )

                db.session.add(query)
                has_queries = True

        if saved_suggestions:
            encounter.status = (
                "queried" if has_queries else "suggested"
            )

        db.session.flush()

        if saved_suggestions:
            capture_initial_drg(
                encounter,
                saved_suggestions
            )

        result = [
            serialize_suggestion(item)
            for item in saved_suggestions
        ]

        db.session.commit()

        return jsonify(result), 200

    except SQLAlchemyError:
        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500

    except Exception:
        db.session.rollback()
        raise


@suggestion_bp.post("/suggestions/<sugg_id>/decision")
def decide_suggestion(sugg_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON object required"
        }), 400

    decision = data.get("decision")
    coder_id = data.get("coder_id")

    if decision not in ("accept", "reject"):
        return jsonify({
            "error": "Decision must be accept or reject"
        }), 422

    if (
        not isinstance(coder_id, str)
        or not coder_id.strip()
        or len(coder_id.strip()) > 100
    ):
        return jsonify({
            "error": "Valid coder_id is required"
        }), 422

    try:
        suggestion = db.session.get(
            SuggestionModel, sugg_id
        )

        if suggestion is None:
            return jsonify({
                "error": "Suggestion not found"
            }), 404

        encounter = db.session.execute(
            db.select(EncounterModel)
            .where(
                EncounterModel.enc_id == suggestion.enc_id
            )
            .with_for_update()
        ).scalar_one()

        db.session.refresh(
            suggestion, with_for_update=True
        )

        if encounter.status == "final":
            return jsonify({
                "error": "Encounter is already finalised"
            }), 409

        if suggestion.status != "pending":
            return jsonify({
                "error": "Suggestion is not pending"
            }), 409

        suggestion.status = (
            "accepted"
            if decision == "accept"
            else "rejected"
        )

        suggestion.coder_id = coder_id.strip()

        suggestion.decided_at = datetime.now(
            timezone.utc
        ).replace(tzinfo=None)

        status = suggestion.status

        db.session.commit()

        return jsonify({
            "status": status
        }), 200

    except SQLAlchemyError:
        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500
