from flask import Blueprint, jsonify
from ..models import EncounterModel, FinalCodeModel, SuggestionModel
from coding.audit.sample import (
    AuditEncounter,
    select_audit_sample,
    build_drg_weight_lookup,
)
from coding.grouping.rules import lookup_drg
from coding.reference.drg_loader import load_drg
from pathlib import Path

bp = Blueprint("audit", __name__)


@bp.get("/audit/sample")
def audit_sample():
    drg_sets = load_drg(Path("data"))
    weight = build_drg_weight_lookup(drg_sets)
    eligible = []
    for e in EncounterModel.query.filter_by(status="grouped").all():
        if not e.drg_result or not e.discharge_date:
            continue
        accepted = (
            SuggestionModel.query.filter_by(enc_id=e.enc_id, status="accepted")
            .order_by(SuggestionModel.confidence.desc(), SuggestionModel.code.asc())
            .all()
        )
        initial_dx = next((x.code for x in accepted if x.type == "dx"), None)
        initial_px = next((x.code for x in accepted if x.type == "px"), None)
        if not initial_dx or not initial_px:
            continue
        try:
            initial_code = lookup_drg(initial_dx, initial_px, e.discharge_date)
            initial_weight = weight(initial_code, e.discharge_date)
            final_weight = weight(e.drg_result.drg_code, e.discharge_date)
        except (ValueError, TypeError):
            continue
        if (
            initial_weight is not None
            and final_weight is not None
            and final_weight > initial_weight
        ):
            eligible.append(AuditEncounter(e.enc_id, initial_weight, final_weight))
    return jsonify(
        {"encounters": select_audit_sample(eligible, sample_pct=10, seed=42)}
    )
