
from datetime import date

from flask import Blueprint, request, jsonify

from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.models.note import NoteModel

encounters_bp = Blueprint("encounters", __name__)


@encounters_bp.route("/api/v1/encounters", methods=["POST"])
def create_encounter():

    data = request.get_json()

    if not data:
        return jsonify({"error": "Request body is required"}), 400

    required_fields = ["patient_ref", "setting"]

    for field in required_fields:
        if not data.get(field):
            return jsonify({"error": f"{field} is required"}), 400

    setting = data["setting"].lower()

    if setting not in ["inpatient", "outpatient"]:
        return jsonify({"error": "Invalid setting"}), 422

    if setting == "inpatient" and not data.get("discharge_date"):
        return jsonify({
            "error": "Discharge date is required for inpatient encounters"
        }), 422

    try:
        encounter = EncounterModel(
            patient_ref=data["patient_ref"],
            setting=setting,
            admit_date=date.fromisoformat(data["admit_date"]) if data.get("admit_date") else None,
            discharge_date=date.fromisoformat(data["discharge_date"]) if data.get("discharge_date") else None,
            dos=date.fromisoformat(data["dos"]) if data.get("dos") else None,
            payer=data.get("payer")
        )

        db.session.add(encounter)
        db.session.flush()

        notes = data.get("notes", [])

        for note in notes:
            new_note = NoteModel(
                enc_id=encounter.enc_id,
                author_role=note["author_role"],
                text=note["text"]
            )
            db.session.add(new_note)

        db.session.commit()

        return jsonify({
            "enc_id": encounter.enc_id
        }), 201

    except (ValueError, TypeError, KeyError):
        db.session.rollback()
        return jsonify({"error": "Invalid request data"}), 400

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to create encounter"}), 500
