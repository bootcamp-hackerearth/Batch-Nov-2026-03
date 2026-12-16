
from datetime import datetime
from flask import Blueprint, jsonify, request
from extensions import db
from config import AUDIT_SAMPLE_PCT, RANDOM_SEED
from coding.models import Encounter, DRGResult
from coding.audit.sample import (
    get_reference_weight_lookup,
    create_audit_encounter,
    get_eligible_encounters,
    select_monthly_audit_sample
)


audit_bp = Blueprint(
    "audit",
    __name__,
    url_prefix="/api/v1"
)


@audit_bp.get("/audit/monthly")
def monthly_audit():
    year = request.args.get("year", type=int)
    month = request.args.get("month", type=int)

    if year is None or not 1 <= year <= 9998:
        return jsonify({"error": "Invalid year"}), 422

    if month is None or not 1 <= month <= 12:
        return jsonify({"error": "Invalid month"}), 422

    start = datetime(year, month, 1)

    if month == 12:
        end = datetime(year + 1, 1, 1)
    else:
        end = datetime(year, month + 1, 1)

    rows = (
        db.session.query(Encounter, DRGResult)
        .outerjoin(
            DRGResult,
            Encounter.enc_id == DRGResult.enc_id
        )
        .filter(
            Encounter.setting == "inpatient",
            Encounter.status.in_(["final", "grouped"]),
            Encounter.finalised_at >= start,
            Encounter.finalised_at < end
        )
        .order_by(Encounter.enc_id)
        .all()
    )

    lookup = get_reference_weight_lookup()

    encounters = []
    skipped = []

    for encounter, drg in rows:
        if (
            encounter.initial_drg_code is None
            or encounter.discharge_date is None
            or drg is None
        ):
            skipped.append(encounter.enc_id)
            continue

        try:
            record = create_audit_encounter(
                enc_id=encounter.enc_id,
                initial_drg_code=encounter.initial_drg_code,
                final_drg_code=drg.drg_code,
                discharge_date=encounter.discharge_date,
                finalised_date=encounter.finalised_at.date(),
                weight_lookup=lookup
            )

            encounters.append(record)

        except ValueError:
            skipped.append(encounter.enc_id)

    eligible = get_eligible_encounters(encounters)

    selected = select_monthly_audit_sample(
        encounters,
        year,
        month,
        AUDIT_SAMPLE_PCT,
        RANDOM_SEED
    )

    return jsonify({
        "year": year,
        "month": month,
        "total_encounters": len(rows),
        "evaluated_encounters": len(encounters),
        "eligible_encounters": len(eligible),
        "sample_percentage": AUDIT_SAMPLE_PCT,
        "selected_count": len(selected),
        "selected_ids": selected,
        "skipped_encounters": skipped
    }), 200