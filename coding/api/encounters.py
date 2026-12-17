"""Encounter CRUD and health check endpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify

from coding.api.errors import APIError
from coding.api.helpers import parse_date, parse_datetime, require_json
from extensions import db
from models import Encounter, Note

encounters_bp = Blueprint("encounters", __name__, url_prefix="/api/v1")


@encounters_bp.get("/health")
def health():
    return jsonify({"status": "ok"}), 200


@encounters_bp.post("/encounters")
def create_encounter():
    data = require_json()
    for required in ("patient_ref", "setting", "dos", "payer"):
        if not data.get(required):
            raise APIError(f"Missing required field '{required}'.", 400)

    setting = str(data["setting"]).strip().lower()
    if setting not in ("inpatient", "outpatient"):
        raise APIError("Field 'setting' must be 'inpatient' or 'outpatient'.", 400)

    if setting == "inpatient" and not data.get("discharge_date"):
        raise APIError("Inpatient encounters require 'discharge_date'.", 422)

    dos = parse_date(data["dos"], "dos")
    admit_date = parse_date(data["admit_date"], "admit_date") if data.get("admit_date") else None
    discharge_date = (
        parse_date(data["discharge_date"], "discharge_date")
        if data.get("discharge_date")
        else None
    )

    enc = Encounter(
        patient_ref=str(data["patient_ref"]).strip(),
        setting=setting,
        admit_date=admit_date,
        discharge_date=discharge_date,
        dos=dos,
        payer=str(data["payer"]).strip(),
        status="open",
    )
    db.session.add(enc)
    db.session.flush()

    for note_item in data.get("notes") or []:
        if not isinstance(note_item, dict) or not note_item.get("text"):
            raise APIError("Each note must include 'text'.", 400)
        role = str(note_item.get("author_role", "physician")).strip().lower()
        if role not in ("physician", "nurse", "other"):
            role = "other"
        db.session.add(
            Note(
                enc_id=enc.enc_id,
                author_role=role,
                text=str(note_item["text"]),
                signed_at=parse_datetime(note_item.get("signed_at")),
            )
        )

    db.session.commit()
    return jsonify({"enc_id": enc.enc_id}), 201


@encounters_bp.get("/encounters")
def list_encounters():
    rows = Encounter.query.order_by(Encounter.dos.desc()).all()
    return jsonify([r.to_dict() for r in rows]), 200


@encounters_bp.get("/encounters/<enc_id>")
def get_encounter(enc_id: str):
    enc = db.session.get(Encounter, enc_id)
    if enc is None:
        raise APIError(f"Encounter '{enc_id}' not found.", 404)
    payload = enc.to_dict()
    payload["notes"] = [n.to_dict() for n in enc.notes]
    payload["suggestions"] = [s.to_dict() for s in enc.suggestions]
    payload["queries"] = [q.to_dict() for q in enc.queries]
    payload["final_codes"] = [fc.to_dict() for fc in enc.final_codes]
    payload["drg_result"] = enc.drg_result.to_dict() if enc.drg_result else None
    return jsonify(payload), 200


@encounters_bp.delete("/encounters/<enc_id>")
def delete_encounter(enc_id: str):
    enc = db.session.get(Encounter, enc_id)
    if enc is None:
        raise APIError(f"Encounter '{enc_id}' not found.", 404)
    db.session.delete(enc)
    db.session.commit()
    return jsonify({"deleted": enc_id}), 200
