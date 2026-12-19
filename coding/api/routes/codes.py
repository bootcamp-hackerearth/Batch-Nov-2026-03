"""ICD-10-CM and ICD-10-PCS code validation endpoints by Date of Service."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, request

from coding.api.extensions import db
from coding.api.models.code_set import CodeSetModel
from coding.api.models.encounter import EncounterModel
from coding.api.services.code_validation_service import (
    get_active_code_set_models,
    validate_code_for_dos,
)

codes_bp = Blueprint("codes", __name__)


def _resolve_dos(data: dict) -> tuple[date | None, tuple | None]:
    """Resolve Date of Service from explicit 'dos' or an existing 'enc_id'."""
    enc_id = data.get("enc_id")
    dos_raw = data.get("dos")

    if dos_raw:
        if not isinstance(dos_raw, str):
            return None, (jsonify({"error": "dos must be an ISO date string (YYYY-MM-DD)"}), 422)
        try:
            return date.fromisoformat(dos_raw.strip()), None
        except ValueError:
            return None, (jsonify({"error": "Invalid dos format; expected YYYY-MM-DD"}), 422)

    if enc_id:
        encounter = db.session.get(EncounterModel, str(enc_id))
        if encounter is None:
            return None, (jsonify({"error": "Encounter not found"}), 404)
        if encounter.dos is None:
            return None, (jsonify({"error": "Encounter does not have a Date of Service (dos)"}), 422)
        return encounter.dos, None

    return None, (jsonify({"error": "Either 'dos' or 'enc_id' is required"}), 422)


@codes_bp.route("/api/v1/code-sets", methods=["GET"])
def list_code_sets():
    """List imported ICD-10 code sets, optionally filtered by DOS and system."""
    dos_param = request.args.get("dos")
    system_param = request.args.get("system")

    try:
        if dos_param:
            dos = date.fromisoformat(dos_param.strip())
            code_sets = get_active_code_set_models(dos=dos, system_or_type=system_param)
        else:
            query = db.session.query(CodeSetModel)
            if system_param:
                from coding.api.services.code_validation_service import (
                    normalize_system,
                    system_aliases,
                )

                canonical_system, _ = normalize_system(system_param)
                query = query.filter(CodeSetModel.system.in_(system_aliases(canonical_system)))
            code_sets = query.order_by(CodeSetModel.code_set_id.asc()).all()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 422

    return jsonify(
        {
            "count": len(code_sets),
            "code_sets": [cs.to_dict() for cs in code_sets],
        }
    ), 200


@codes_bp.route("/api/v1/codes/validate", methods=["POST"])
def validate_codes():
    """Validate one or more ICD-10-CM / ICD-10-PCS codes for a Date of Service.

    Accepts either a single code payload:
      {"code": "I21.02", "system": "ICD-10-CM", "dos": "2025-05-12"}
    or a batch payload:
      {"dos": "2025-05-12", "codes": [{"code": "I21.02", "type": "dx"}, ...]}
    ('enc_id' may be supplied instead of 'dos' to validate against that encounter's DOS.)
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "JSON request body is required"}), 400

    dos, err_response = _resolve_dos(data)
    if err_response is not None:
        return err_response

    require_billable = data.get("require_billable", True)
    if not isinstance(require_billable, bool):
        return jsonify({"error": "'require_billable' must be a boolean"}), 422

    # Batch mode
    if "codes" in data:
        codes = data["codes"]
        if not isinstance(codes, list) or len(codes) == 0:
            return jsonify({"error": "'codes' must be a non-empty list"}), 422

        results = []
        for item in codes:
            if not isinstance(item, dict):
                return jsonify({"error": "Each item in 'codes' must be an object"}), 422
            code = item.get("code")
            system_or_type = item.get("system") or item.get("type")
            try:
                result = validate_code_for_dos(
                    code=code,
                    system_or_type=system_or_type,
                    dos=dos,
                    require_billable=require_billable,
                )
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 422
            results.append(result)

        all_valid = all(r["valid"] for r in results)
        return jsonify(
            {
                "dos": dos.isoformat(),
                "all_valid": all_valid,
                "results": results,
            }
        ), 200

    # Single-code mode
    code = data.get("code")
    system_or_type = data.get("system") or data.get("type")
    if not code or not system_or_type:
        return jsonify(
            {"error": "'code' and 'system' (or 'type') are required, or supply a 'codes' list"}
        ), 422

    try:
        result = validate_code_for_dos(
            code=code,
            system_or_type=system_or_type,
            dos=dos,
            require_billable=require_billable,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 422

    return jsonify(result), 200
