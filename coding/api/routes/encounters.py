"""Encounter, clinical note, and encounter finalisation API endpoints."""

from __future__ import annotations

from datetime import date, datetime

from flask import Blueprint, jsonify, request

from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.models.note import NoteModel
from coding.api.services.finalisation_service import (
    FinalisationError,
    finalise_encounter_record,
)

encounters_bp = Blueprint("encounters", __name__)

VALID_SETTINGS = frozenset({"inpatient", "outpatient"})
VALID_AUTHOR_ROLES = frozenset({"physician", "nurse", "other"})


def _parse_iso_date(value: object, field_name: str) -> date | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(f"'{field_name}' must be an ISO date string (YYYY-MM-DD)")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid '{field_name}' format; expected YYYY-MM-DD") from exc


def _parse_iso_datetime(value: object, field_name: str) -> datetime | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(f"'{field_name}' must be an ISO datetime string")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        return dt.replace(tzinfo=None)
    except ValueError as exc:
        raise ValueError(f"Invalid '{field_name}' ISO datetime format") from exc


def _build_note_model(enc_id: str, note_data: object) -> NoteModel:
    if not isinstance(note_data, dict):
        raise ValueError("Each note must be a JSON object")

    author_role = note_data.get("author_role")
    text = note_data.get("text")

    if not isinstance(author_role, str) or author_role.strip().lower() not in VALID_AUTHOR_ROLES:
        raise ValueError(
            "author_role must be one of: physician, nurse, other"
        )
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Note 'text' is required and must be non-empty")

    signed_at = _parse_iso_datetime(note_data.get("signed_at"), "signed_at")

    return NoteModel(
        enc_id=enc_id,
        author_role=author_role.strip().lower(),
        text=text.strip(),
        signed_at=signed_at,
    )


@encounters_bp.route("/api/v1/encounters", methods=["POST"])
def create_encounter():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Request body is required"}), 400

    for field in ("patient_ref", "setting"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            return jsonify({"error": f"{field} is required"}), 400

    setting = data["setting"].strip().lower()
    if setting not in VALID_SETTINGS:
        return jsonify({"error": "Invalid setting; expected 'inpatient' or 'outpatient'"}), 422

    if setting == "inpatient" and not data.get("discharge_date"):
        return jsonify({"error": "Discharge date is required for inpatient encounters"}), 422

    try:
        admit_date = _parse_iso_date(data.get("admit_date"), "admit_date")
        discharge_date = _parse_iso_date(data.get("discharge_date"), "discharge_date")
        dos = _parse_iso_date(data.get("dos"), "dos")

        if admit_date and discharge_date and discharge_date < admit_date:
            return jsonify({"error": "discharge_date cannot be earlier than admit_date"}), 422

        # Default DOS to admit_date or discharge_date if omitted
        if dos is None:
            dos = admit_date or discharge_date

        encounter = EncounterModel(
            patient_ref=data["patient_ref"].strip(),
            setting=setting,
            admit_date=admit_date,
            discharge_date=discharge_date,
            dos=dos,
            payer=data["payer"].strip() if isinstance(data.get("payer"), str) and data["payer"].strip() else None,
        )

        db.session.add(encounter)
        db.session.flush()

        notes_payload = data.get("notes", [])
        if notes_payload is not None:
            if not isinstance(notes_payload, list):
                db.session.rollback()
                return jsonify({"error": "'notes' must be a list"}), 422
            for note_item in notes_payload:
                db.session.add(_build_note_model(encounter.enc_id, note_item))

        db.session.commit()

        return jsonify(encounter.to_dict(include_relations=True)), 201

    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 422

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to create encounter"}), 500


@encounters_bp.route("/api/v1/encounters", methods=["GET"])
def list_encounters():
    """Retrieve all encounters with optional status, setting, and patient_ref filters."""
    query = db.session.query(EncounterModel)

    status = request.args.get("status")
    setting = request.args.get("setting")
    patient_ref = request.args.get("patient_ref")

    if status:
        query = query.filter(EncounterModel.status == status.strip().lower())
    if setting:
        query = query.filter(EncounterModel.setting == setting.strip().lower())
    if patient_ref:
        query = query.filter(EncounterModel.patient_ref == patient_ref.strip())

    encounters = query.all()
    return jsonify(
        {
            "count": len(encounters),
            "encounters": [enc.to_dict(include_relations=False) for enc in encounters],
        }
    ), 200


@encounters_bp.route("/api/v1/encounters/<string:enc_id>", methods=["GET"])
def get_encounter(enc_id: str):
    """Retrieve a single encounter with its notes, suggestions, queries, and final codes."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    return jsonify(encounter.to_dict(include_relations=True)), 200


@encounters_bp.route("/api/v1/encounters/<string:enc_id>/notes", methods=["POST"])
def add_clinical_note(enc_id: str):
    """Add a clinical note to an existing encounter."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.status == "final":
        return jsonify({"error": "Cannot add notes to a finalised encounter"}), 409

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body is required"}), 400

    try:
        note = _build_note_model(enc_id, data)
        db.session.add(note)
        db.session.commit()
        return jsonify(note.to_dict()), 201
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 422
    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to add clinical note"}), 500


@encounters_bp.route("/api/v1/encounters/<string:enc_id>/notes", methods=["GET"])
def list_clinical_notes(enc_id: str):
    """Retrieve all clinical notes for an encounter."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    return jsonify(
        {
            "enc_id": encounter.enc_id,
            "count": len(encounter.notes),
            "notes": [note.to_dict() for note in encounter.notes],
        }
    ), 200


@encounters_bp.route("/api/v1/encounters/<string:enc_id>/finalise", methods=["POST"])
def finalise_encounter(enc_id: str):
    """Validate and finalise an encounter using coding.finalise.checks rules."""
    data = request.get_json(silent=True)

    if not isinstance(data, dict) or not isinstance(data.get("codes"), list):
        return jsonify({"error": "Codes list is required"}), 422

    codes = data["codes"]
    if not codes:
        return jsonify({"error": "At least one code is required"}), 422

    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.status == "final":
        return jsonify({"error": "Encounter is already finalised"}), 409

    try:
        persisted_codes = finalise_encounter_record(encounter, codes)
        db.session.commit()

        return jsonify(
            {
                "enc_id": encounter.enc_id,
                "status": encounter.status,
                "final_codes": [fc.to_dict() for fc in persisted_codes],
            }
        ), 200

    except FinalisationError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 422

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to finalise encounter"}), 500


@encounters_bp.route("/api/v1/encounters/<string:enc_id>/final-codes", methods=["GET"])
def list_final_codes(enc_id: str):
    """Retrieve finalised codes for an encounter."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    return jsonify(
        {
            "enc_id": encounter.enc_id,
            "status": encounter.status,
            "count": len(encounter.final_codes),
            "final_codes": [fc.to_dict() for fc in encounter.final_codes],
        }
    ), 200
