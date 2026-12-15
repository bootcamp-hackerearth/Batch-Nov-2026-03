from coding.workflow import update_encounter_status
from flask import Blueprint, jsonify, request
from datetime import datetime, timedelta, timezone
from flask import Blueprint, jsonify
from sqlalchemy import or_
from extensions import db
from config import QUERY_DUE_HOURS
from coding.models import (
    Encounter, Note, CodeSet, Code, Suggestion, Query
)
from coding.suggest.sentences import split_sentences
from coding.suggest.rules import generate_rule_candidates
from coding.suggest.classifier import CodeSuggestionClassifier
from coding.suggest.evidence import EvidenceProcessor
from coding.routing.batch import process_batch
from coding.routing.confidence import check_confidence


suggestion_bp = Blueprint(
    "suggestions",
    __name__,
    url_prefix="/api/v1"
)


@suggestion_bp.post("/encounters/<enc_id>/suggest")
def generate_suggestions(enc_id):
    encounter = db.session.get(Encounter, enc_id)

    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.status in ["final", "grouped"]:
        return jsonify({"error": "Encounter already finalised"}), 409

    if Suggestion.query.filter_by(enc_id=enc_id).first():
        return jsonify({"error": "Suggestions already generated"}), 409

    dos = (
        encounter.dos or encounter.discharge_date
        if encounter.setting == "inpatient"
        else encounter.dos
    )

    if dos is None:
        return jsonify({"error": "Date of service is missing"}), 422

    notes = Note.query.filter_by(enc_id=enc_id).all()

    if not notes:
        return jsonify({"error": "No clinical notes found"}), 422

    try:
        active_sets = CodeSet.query.filter(
            CodeSet.effective_from <= dos,
            or_(
                CodeSet.effective_to >= dos,
                CodeSet.effective_to.is_(None)
            ),
            CodeSet.system.in_(["ICD-10-CM", "ICD-10-PCS"])
        ).all()

        if not active_sets:
            return jsonify({"error": "No valid code sets for DOS"}), 422

        code_sets = []

        for cs in active_sets:
            codes = Code.query.filter_by(
                code_set_id=cs.code_set_id,
                billable=True
            ).all()

            code_sets.append({
                "code_set_id": cs.code_set_id,
                "system": cs.system,
                "version": cs.version,
                "effective_from": cs.effective_from,
                "effective_to": cs.effective_to,
                "codes": codes
            })

        classifier = CodeSuggestionClassifier()
        processor = EvidenceProcessor()
        best_suggestions = {}

        for note in notes:
            sentences = split_sentences(note.text)

            candidates = generate_rule_candidates(
                sentences=sentences,
                code_sets=code_sets,
                dos=dos
            )

            scored = classifier.score_candidates(candidates)

            results = processor.generate_suggestions(
                candidates=scored,
                enc_id=enc_id,
                evidence_note_id=note.note_id,
                sentences=sentences
            )

            for item in results:
                key = (item["code_set_id"], item["code"])

                if (
                    key not in best_suggestions
                    or item["confidence"] >
                    best_suggestions[key]["confidence"]
                ):
                    best_suggestions[key] = item

        response = []
        encounter.status = "suggested"

        for item in best_suggestions.values():
            related_codes = {}

            if check_confidence(item["confidence"]) == "queried":
                alternative = Code.query.filter(
                    Code.code_set_id == item["code_set_id"],
                    Code.code.startswith(item["code"][:3]),
                    Code.code != item["code"],
                    Code.billable.is_(True)
                ).order_by(Code.code).first()

                if alternative is None:
                    raise ValueError(
                        f"No alternative code found for {item['code']}"
                    )

                related_codes[item["code"]] = alternative.code

            for routed, query in process_batch([item], related_codes):
                db.session.add(Suggestion(**routed))

                if query is not None:
                    created_at = datetime.now(
                        timezone.utc
                    ).replace(tzinfo=None)

                    db.session.add(Query(
                        query_id=query.query_id,
                        enc_id=enc_id,
                        question=query.question,
                        options=query.options,
                        response=query.response,
                        status=query.status,
                        created_at=created_at,
                        due_at=created_at + timedelta(
                            hours=QUERY_DUE_HOURS
                        )
                    ))

                    encounter.status = "queried"

                response.append(routed)

        db.session.commit()

        return jsonify(response), 200

    except ValueError as error:
        db.session.rollback()
        return jsonify({"error": str(error)}), 422

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Suggestion generation failed"}), 500

@suggestion_bp.post("/suggestions/<sugg_id>/decision")
def decide_suggestion(sugg_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    decision = data.get("decision")
    coder_id = data.get("coder_id")

    if decision not in ["accept", "reject"]:
        return jsonify({"error": "Invalid decision"}), 422

    if not isinstance(coder_id, str) or not coder_id.strip():
        return jsonify({"error": "Coder ID is required"}), 422

    suggestion = db.session.get(Suggestion, sugg_id)

    if suggestion is None:
        return jsonify({"error": "Suggestion not found"}), 404

    if suggestion.status != "pending":
        return jsonify({"error": "Suggestion is not pending"}), 409

    try:
        suggestion.status = (
            "accepted" if decision == "accept" else "rejected"
        )
        update_encounter_status(suggestion.enc_id)


        db.session.commit()

        return jsonify({"status": suggestion.status}), 200

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to save decision"}), 500


@suggestion_bp.post("/suggestions/<sugg_id>/review")
def review_queried_suggestion(sugg_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    coder_id = data.get("coder_id")

    if not isinstance(coder_id, str) or not coder_id.strip():
        return jsonify({"error": "Coder ID is required"}), 422

    suggestion = db.session.get(Suggestion, sugg_id)

    if suggestion is None:
        return jsonify({"error": "Suggestion not found"}), 404

    if suggestion.status != "queried":
        return jsonify({"error": "Suggestion is not queried"}), 409

    encounter = db.session.get(Encounter, suggestion.enc_id)

    if encounter.status in ["final", "grouped"]:
        return jsonify({"error": "Encounter already finalised"}), 409

    unresolved = Query.query.filter(
        Query.enc_id == suggestion.enc_id,
        Query.status != "closed"
    ).count()

    if unresolved:
        return jsonify({"error": "Unresolved clinician queries"}), 422

    try:
        suggestion.status = "pending"

        update_encounter_status(suggestion.enc_id)

        db.session.commit()

        return jsonify({"status": suggestion.status}), 200

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to review suggestion"}), 500