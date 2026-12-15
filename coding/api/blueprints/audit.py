import random
from flask import Blueprint, jsonify
from ..models import EncounterModel
bp=Blueprint("audit",__name__)
@bp.get("/audit/sample")
def audit_sample():
    # Audit eligibility requires comparable initial and final DRG weights. The
    # current schema has no initial DRG field, so only explicitly marked rows can qualify.
    eligible=[]
    for e in EncounterModel.query.filter_by(status="grouped").all():
        initial=getattr(e,"initial_drg_weight",None)
        final=getattr(e.drg_result,"weight",None) if e.drg_result else None
        if initial is not None and final is not None and final > initial: eligible.append(e.enc_id)
    rng=random.Random(42); return jsonify({"encounters":rng.sample(eligible,int(len(eligible)*.10))})
