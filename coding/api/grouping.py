"""MS-DRG grouping and upcoding audit endpoints."""

from __future__ import annotations

from types import SimpleNamespace

from flask import Blueprint, jsonify

from coding.api.errors import APIError
from coding.api.helpers import get_drg_sets
from coding.audit.sample import AuditEncounter, select_audit_sample
from coding.grouping.drg import DRGGroupingError, group_final_codes
from coding.reference.drg_loader import DRGSet
from config import AUDIT_SAMPLE_PCT, RANDOM_SEED
from extensions import db
from models import DRGResult, Encounter

grouping_bp = Blueprint("grouping", __name__, url_prefix="/api/v1")


@grouping_bp.post("/encounters/<enc_id>/group")
def group_encounter_route(enc_id: str):
    enc = db.session.get(Encounter, enc_id)
    if enc is None:
        raise APIError(f"Encounter '{enc_id}' not found.", 404)

    final_codes_ns = [
        SimpleNamespace(
            encounter_id=fc.enc_id,
            code=fc.code,
            code_type="ICD-10-CM" if fc.type == "dx" else "ICD-10-PCS",
            seq=fc.seq,
            poa=fc.poa,
        )
        for fc in enc.final_codes
    ]

    try:
        drg_res = group_final_codes(
            enc_id=enc.enc_id,
            status=enc.status,
            discharge_date=enc.discharge_date or enc.dos,
            patient_type=enc.setting,
            final_codes=final_codes_ns,
        )
    except DRGGroupingError as exc:
        raise APIError(str(exc), 422) from exc

    existing = db.session.get(DRGResult, enc.enc_id)
    if existing is None:
        db.session.add(
            DRGResult(
                enc_id=enc.enc_id,
                drg_code=drg_res.drg_code,
                drg_version=drg_res.drg_version,
                grouped_at=drg_res.grouped_at.replace(tzinfo=None),
            )
        )
    else:
        existing.drg_code = drg_res.drg_code
        existing.drg_version = drg_res.drg_version
        existing.grouped_at = drg_res.grouped_at.replace(tzinfo=None)

    enc.status = "grouped"
    db.session.commit()
    return jsonify({"drg_code": drg_res.drg_code, "drg_version": drg_res.drg_version}), 200


@grouping_bp.get("/audit/sample")
def get_audit_sample():
    drg_sets = get_drg_sets()
    grouped = Encounter.query.filter_by(status="grouped").all()
    audit_list: list[AuditEncounter] = []
    for enc in grouped:
        if enc.drg_result is None:
            continue
        drg_obj = DRGSet.lookup_by_dos(
            drg_sets, enc.drg_result.drg_code, enc.discharge_date or enc.dos
        )
        final_w = drg_obj.Weight if drg_obj and drg_obj.Weight is not None else 1.0
        audit_list.append(
            AuditEncounter(
                enc_id=enc.enc_id,
                initial_weight=final_w,
                final_weight=final_w,
                finalised_date=enc.discharge_date or enc.dos,
            )
        )
    selected = select_audit_sample(
        audit_list, sample_pct=float(AUDIT_SAMPLE_PCT), seed=RANDOM_SEED
    )
    return jsonify({"selected": selected, "total_grouped": len(audit_list)}), 200
