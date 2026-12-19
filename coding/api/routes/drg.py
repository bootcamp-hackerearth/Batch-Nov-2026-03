"""MS-DRG reference lookup and encounter DRG grouping API endpoints."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, request

from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.services.drg_service import (
    DRGGroupingError,
    group_encounter_record,
    lookup_drg_reference,
    search_drg_references,
)

drg_bp = Blueprint("drg", __name__)


def _parse_optional_date(raw_value: object, field_name: str) -> date | None:
    if raw_value is None or raw_value == "":
        return None
    if not isinstance(raw_value, str):
        raise ValueError(f"'{field_name}' must be an ISO date string (YYYY-MM-DD).")
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid '{field_name}' format; expected YYYY-MM-DD.") from exc


@drg_bp.route("/api/v1/drg/reference", methods=["GET"])
def get_drg_reference():
    """Search MS-DRG reference records imported from data/ms-drg/*.txt."""
    code = request.args.get("code")
    dos_param = request.args.get("dos")
    mdc = request.args.get("mdc")
    drg_type = request.args.get("type")
    limit_param = request.args.get("limit", "100")

    try:
        dos = _parse_optional_date(dos_param, "dos")
        limit = int(limit_param)
        if not 1 <= limit <= 1000:
            return jsonify({"error": "'limit' must be between 1 and 1000"}), 422
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 422

    records = search_drg_references(
        code=code,
        dos=dos,
        mdc=mdc,
        drg_type=drg_type,
        limit=limit,
    )
    return jsonify({"count": len(records), "drg_codes": records}), 200


@drg_bp.route("/api/v1/encounters/<string:enc_id>/drg", methods=["POST"])
def group_encounter_drg(enc_id: str):
    """Group a finalised inpatient encounter into an MS-DRG and persist drg_result."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.status != "final":
        return jsonify(
            {"error": "Encounter must be finalised before DRG grouping."}
        ), 409

    if encounter.drg_result is not None:
        return jsonify(
            {"error": "DRG result already exists for this encounter."}
        ), 409

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    initial_drg_code = data.get("initial_drg_code")
    try:
        finalised_date = _parse_optional_date(data.get("finalised_date"), "finalised_date")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 422

    try:
        drg_model, drg_ref = group_encounter_record(
            encounter=encounter,
            initial_drg_code=initial_drg_code,
            finalised_date=finalised_date,
        )
        db.session.commit()

        payload = drg_model.to_dict()
        if drg_ref is not None:
            payload["description"] = drg_ref["description"]
            payload["mdc"] = drg_ref["mdc"]
            payload["drg_type"] = drg_ref["drg_type"]
            payload["code_set_id"] = drg_ref["code_set_id"]

        return jsonify(payload), 201

    except (DRGGroupingError, ValueError) as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 422

    except Exception as exc:
        db.session.rollback()
        return jsonify(
            {"error": "Failed to group encounter DRG", "details": str(exc)}
        ), 500


@drg_bp.route("/api/v1/encounters/<string:enc_id>/drg", methods=["GET"])
def get_encounter_drg(enc_id: str):
    """Retrieve the persisted MS-DRG grouping result for an encounter."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.drg_result is None:
        return jsonify({"error": "DRG result not found for this encounter"}), 404

    payload = encounter.drg_result.to_dict()
    if encounter.discharge_date is not None:
        drg_ref = lookup_drg_reference(
            encounter.drg_result.drg_code,
            encounter.discharge_date,
        )
        if drg_ref is not None:
            payload["description"] = drg_ref["description"]
            payload["mdc"] = drg_ref["mdc"]
            payload["drg_type"] = drg_ref["drg_type"]
            payload["code_set_id"] = drg_ref["code_set_id"]

    return jsonify(payload), 200
