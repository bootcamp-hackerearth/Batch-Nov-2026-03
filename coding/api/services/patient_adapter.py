"""Validation and normalization for direct patient encounter JSON."""

from datetime import date
from typing import Any


class PatientPayloadError(ValueError):
    """Raised when patient encounter JSON is malformed."""


def _date(value: Any, field: str) -> date | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise PatientPayloadError(f"{field} must be an ISO date string")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise PatientPayloadError(f"Invalid {field}: {value}") from exc


def parse_patient_payload(payload: Any) -> dict[str, Any]:
    """Normalize `{encounter, notes}` JSON, including the PDF's date field."""
    if not isinstance(payload, dict):
        raise PatientPayloadError("JSON object required")
    encounter_data = payload.get("encounter", payload)
    if not isinstance(encounter_data, dict):
        raise PatientPayloadError("encounter must be a JSON object")
    encounter = dict(encounter_data)
    if "dos" not in encounter and "date_of_service" in encounter:
        encounter["dos"] = encounter["date_of_service"]
    for key in ("admit_date", "discharge_date", "dos"):
        encounter[key] = _date(encounter.get(key), key)
    notes = payload.get("notes", [])
    if not isinstance(notes, list) or any(not isinstance(note, dict) for note in notes):
        raise PatientPayloadError("notes must be a list of JSON objects")
    return {"encounter": encounter, "notes": notes}
