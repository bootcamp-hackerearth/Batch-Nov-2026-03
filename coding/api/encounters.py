from datetime import date, datetime, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from coding.extensions import db
from coding.models.encounter import EncounterModel, NoteModel


encounter_bp = Blueprint(
    "encounters",
    __name__,
    url_prefix="/api/v1"
)


def required_text(data, field, max_length=None):
    value = data.get(field)

    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required")

    value = value.strip()

    if max_length and len(value) > max_length:
        raise ValueError(f"{field} is too long")

    return value


def parse_date(data, field):
    value = data.get(field)

    if value is None:
        return None

    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError(
            f"{field} must be in YYYY-MM-DD format"
        )


@encounter_bp.post("/encounters")
def create_encounter():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON object required"
        }), 400

    try:
        patient_ref = required_text(
            data, "patient_ref", 100
        )

        payer = required_text(data, "payer", 100)
        setting = required_text(data, "setting")

        if setting not in ("inpatient", "outpatient"):
            raise ValueError("Invalid encounter setting")

        admit_date = parse_date(data, "admit_date")
        discharge_date = parse_date(data, "discharge_date")
        dos = parse_date(data, "dos")

        if setting == "inpatient":
            if discharge_date is None:
                raise ValueError(
                    "discharge_date is required for inpatient encounters"
                )

            if admit_date is None:
                raise ValueError(
                    "admit_date is required for inpatient encounters"
                )

        if setting == "outpatient" and dos is None:
            raise ValueError(
                "dos is required for outpatient encounters"
            )

        if admit_date and discharge_date:
            if discharge_date < admit_date:
                raise ValueError(
                    "discharge_date cannot precede admit_date"
                )

        notes = data.get("notes", [])

        if not isinstance(notes, list):
            raise ValueError("notes must be a list")

        encounter = EncounterModel(
            patient_ref=patient_ref,
            setting=setting,
            admit_date=admit_date,
            discharge_date=discharge_date,
            dos=dos,
            payer=payer,
            status="open"
        )

        for item in notes:
            if not isinstance(item, dict):
                raise ValueError("Invalid clinical note")

            role = required_text(item, "author_role")

            if role not in ("physician", "nurse", "other"):
                raise ValueError("Invalid author_role")

            note_text = required_text(item, "text")

            signed_at = datetime.fromisoformat(
                required_text(item, "signed_at")
                .replace("Z", "+00:00")
            )

            if signed_at.tzinfo is None:
                raise ValueError(
                    "signed_at must include a timezone"
                )

            signed_at = signed_at.astimezone(
                timezone.utc
            ).replace(tzinfo=None)

            encounter.notes.append(
                NoteModel(
                    author_role=role,
                    text=note_text,
                    signed_at=signed_at
                )
            )

        db.session.add(encounter)
        db.session.flush()

        enc_id = encounter.enc_id

        db.session.commit()

        return jsonify({
            "enc_id": enc_id
        }), 201

    except ValueError as exc:
        db.session.rollback()

        return jsonify({
            "error": str(exc)
        }), 422

    except SQLAlchemyError:
        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500