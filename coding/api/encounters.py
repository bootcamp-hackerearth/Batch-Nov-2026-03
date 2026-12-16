from datetime import date, datetime, timezone
from flask import Blueprint, jsonify, request
from extensions import db
from coding.models import Encounter, Note
from coding.audit.sample import (
    get_reference_weight_lookup,
    validate_drg_weight
)


encounter_bp = Blueprint(
    "encounters",
    __name__,
    url_prefix="/api/v1"
)


@encounter_bp.post("/encounters")
def create_encounter():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    if not data.get("patient_ref"):
        return jsonify({"error": "Patient reference is required"}), 422

    setting = data.get("setting")

    if setting not in ["inpatient", "outpatient"]:
        return jsonify({"error": "Invalid encounter setting"}), 422

    if setting == "inpatient" and not data.get("discharge_date"):
        return jsonify({"error": "Discharge date is required"}), 422

    if setting == "outpatient" and not data.get("dos"):
        return jsonify({"error": "Date of service is required"}), 422

    initial_drg_code = data.get("initial_drg_code")

    if initial_drg_code is not None:
        if setting != "inpatient":
            return jsonify({
                "error": "Initial DRG requires an inpatient encounter"
            }), 422

        if (
            not isinstance(initial_drg_code, str)
            or len(initial_drg_code) != 3
            or not initial_drg_code.isascii()
            or not initial_drg_code.isdigit()
        ):
            return jsonify({
                "error": "Initial DRG must be a three-digit code"
            }), 422

    notes = data.get("notes", [])

    if not isinstance(notes, list):
        return jsonify({"error": "Notes must be a list"}), 422

    try:
        encounter = Encounter(
            patient_ref=data["patient_ref"],
            setting=setting,
            admit_date=date.fromisoformat(data["admit_date"])
            if data.get("admit_date") else None,
            discharge_date=date.fromisoformat(data["discharge_date"])
            if data.get("discharge_date") else None,
            dos=date.fromisoformat(data["dos"])
            if data.get("dos") else None,
            payer=data.get("payer"),
            initial_drg_code=initial_drg_code,
            status="open"
        )

        if initial_drg_code is not None:
            lookup = get_reference_weight_lookup()

            weight = lookup(
                initial_drg_code,
                encounter.discharge_date
            )

            validate_drg_weight(weight)

        db.session.add(encounter)
        db.session.flush()

        for item in notes:
            if not isinstance(item, dict):
                raise ValueError("Invalid note")

            if item.get("author_role") not in [
                "physician", "nurse", "other"
            ]:
                raise ValueError("Invalid author role")

            if not isinstance(item.get("text"), str) or not item["text"].strip():
                raise ValueError("Note text is required")

            note = Note(
                enc_id=encounter.enc_id,
                author_role=item["author_role"],
                text=item["text"],
                signed_at=datetime.now(timezone.utc).replace(tzinfo=None)
            )

            db.session.add(note)

        db.session.commit()

        return jsonify({"enc_id": encounter.enc_id}), 201

    except (ValueError, TypeError) as error:
        db.session.rollback()
        return jsonify({"error": str(error)}), 422

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to create encounter"}), 500