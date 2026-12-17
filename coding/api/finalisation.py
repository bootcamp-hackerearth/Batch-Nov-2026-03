"""Encounter finalisation endpoint."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from flask import Blueprint, jsonify

from coding.api.errors import APIError
from coding.api.helpers import get_icd10_sets, require_json
from coding.finalise.checks import (
    FinalCode as FinalCodeCheck,
    FinalisationError,
    validate_finalisation,
)
from extensions import db
from models import Encounter, FinalCode

finalisation_bp = Blueprint("finalisation", __name__, url_prefix="/api/v1")


@finalisation_bp.post("/encounters/<enc_id>/finalise")
def finalise_encounter_route(enc_id: str):
    enc = db.session.get(Encounter, enc_id)
    if enc is None:
        raise APIError(f"Encounter '{enc_id}' not found.", 404)

    data = require_json()
    raw_codes = data.get("codes")
    if not isinstance(raw_codes, list) or not raw_codes:
        raise APIError("Field 'codes' must be a non-empty list.", 400)

    icd10_sets = get_icd10_sets()

    def _is_valid_for_dos(norm_code: str, dos_str: str) -> bool:
        dos_date = date.fromisoformat(dos_str)
        for cs in icd10_sets.values():
            if cs.is_valid_on(dos_date) and cs.get_code(norm_code) is not None:
                return True
        return False

    final_checks: list[FinalCodeCheck] = []
    for idx, item in enumerate(raw_codes, start=1):
        code_val = str(item.get("code", "")).strip()
        raw_type = str(item.get("type", "dx")).strip()
        code_type = (
            "ICD-10-CM" if raw_type.lower() in ("dx", "icd-10-cm") else "ICD-10-PCS"
        )
        poa = item.get("poa")
        final_checks.append(
            FinalCodeCheck(
                encounter_id=enc.enc_id,
                code=code_val,
                code_type=code_type,
                seq=int(item.get("seq", idx)),
                poa=poa,
                is_principal=(code_type == "ICD-10-CM" and int(item.get("seq", idx)) == 1),
            )
        )

    enc_ns = SimpleNamespace(
        enc_id=enc.enc_id,
        dos=enc.dos.isoformat(),
        patient_type=enc.setting,
        status=enc.status,
    )
    try:
        validate_finalisation(
            encounter=enc_ns,
            suggestions=[s.to_dict() for s in enc.suggestions],
            queries=[q.to_dict() for q in enc.queries],
            final_codes=final_checks,
            code_validator=_is_valid_for_dos,
        )
    except FinalisationError as exc:
        raise APIError(str(exc), 422) from exc

    FinalCode.query.filter_by(enc_id=enc.enc_id).delete()
    for fc in final_checks:
        db.session.add(
            FinalCode(
                enc_id=enc.enc_id,
                seq=fc.seq,
                code=fc.code,
                type="dx" if fc.code_type == "ICD-10-CM" else "px",
                poa=fc.poa,
            )
        )
    enc.status = "final"
    db.session.commit()
    return jsonify({"status": enc.status}), 200
