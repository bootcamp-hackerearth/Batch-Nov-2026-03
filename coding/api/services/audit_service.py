"""Upcoding audit eligibility and sampling service reusing coding.audit.sample."""

from __future__ import annotations

from typing import Any

from config import AUDIT_SAMPLE_PCT, RANDOM_SEED
from coding.api.extensions import db
from coding.api.models.audit_sample import AuditSampleModel
from coding.api.models.drg_result import DRGResultModel
from coding.api.models.encounter import EncounterModel
from coding.api.services.drg_service import db_drg_weight_lookup
from coding.audit.sample import (
    AuditEncounter,
    create_audit_encounter,
    filter_monthly_encounters,
    get_eligible_encounters,
    is_eligible_for_audit,
    select_audit_sample,
    select_monthly_audit_sample,
)


def _load_auditable_drg_results() -> list[DRGResultModel]:
    """Return grouped encounters that have both initial and final DRG weights recorded."""
    return (
        db.session.query(DRGResultModel)
        .filter(
            DRGResultModel.initial_drg_code.isnot(None),
            DRGResultModel.initial_weight.isnot(None),
            DRGResultModel.final_weight.isnot(None),
        )
        .order_by(DRGResultModel.enc_id.asc())
        .all()
    )


def _to_audit_encounter(row: DRGResultModel) -> AuditEncounter:
    finalised_date = row.finalised_date or (row.grouped_at.date() if row.grouped_at else None)
    return AuditEncounter(
        enc_id=row.enc_id,
        initial_weight=float(row.initial_weight),
        final_weight=float(row.final_weight),
        finalised_date=finalised_date,
    )


def evaluate_encounter_audit(
    encounter: EncounterModel,
    initial_drg_code: str | None = None,
    persist_initial: bool = False,
) -> dict[str, Any]:
    """Evaluate upcoding audit eligibility for a single grouped encounter."""
    drg_result = encounter.drg_result
    if drg_result is None:
        raise ValueError("Encounter must be grouped into a DRG before audit evaluation.")

    if encounter.discharge_date is None:
        raise ValueError("Encounter discharge_date is required for DRG weight lookup.")

    effective_initial_code = (
        str(initial_drg_code).strip()
        if initial_drg_code is not None and str(initial_drg_code).strip()
        else drg_result.initial_drg_code
    )
    if not effective_initial_code:
        raise ValueError(
            "initial_drg_code is required to evaluate upcoding audit eligibility "
            "(provide it during DRG grouping or pass initial_drg_code)."
        )
    if effective_initial_code.isdigit():
        effective_initial_code = effective_initial_code.zfill(3)

    eff_finalised_date = drg_result.finalised_date or drg_result.grouped_at.date()

    audit_enc = create_audit_encounter(
        enc_id=encounter.enc_id,
        initial_drg_code=effective_initial_code,
        final_drg_code=drg_result.drg_code,
        discharge_date=encounter.discharge_date,
        finalised_date=eff_finalised_date,
        weight_lookup=db_drg_weight_lookup,
    )
    eligible = is_eligible_for_audit(audit_enc.initial_weight, audit_enc.final_weight)

    if persist_initial:
        drg_result.initial_drg_code = effective_initial_code
        drg_result.initial_weight = audit_enc.initial_weight
        drg_result.final_weight = audit_enc.final_weight
        drg_result.eligible_for_audit = eligible
        drg_result.finalised_date = eff_finalised_date

    return {
        "enc_id": encounter.enc_id,
        "initial_drg_code": effective_initial_code,
        "final_drg_code": drg_result.drg_code,
        "drg_version": drg_result.drg_version,
        "discharge_date": encounter.discharge_date.isoformat(),
        "finalised_date": eff_finalised_date.isoformat(),
        "initial_weight": audit_enc.initial_weight,
        "final_weight": audit_enc.final_weight,
        "weight_delta": round(audit_enc.final_weight - audit_enc.initial_weight, 4),
        "eligible_for_audit": eligible,
    }


def list_eligible_audit_encounters(
    year: int | None = None,
    month: int | None = None,
) -> dict[str, Any]:
    """Return all grouped encounters eligible for upcoding audit (final_weight > initial_weight)."""
    if (year is None) != (month is None):
        raise ValueError("Both 'year' and 'month' must be provided together for monthly filtering.")

    rows = _load_auditable_drg_results()
    rows_by_id = {row.enc_id: row for row in rows}
    audit_encounters = [_to_audit_encounter(row) for row in rows]

    if year is not None and month is not None:
        audit_encounters = filter_monthly_encounters(audit_encounters, year, month)

    eligible = get_eligible_encounters(audit_encounters)

    eligible_payload = []
    for item in eligible:
        row = rows_by_id[item.enc_id]
        eligible_payload.append(
            {
                "enc_id": item.enc_id,
                "initial_drg_code": row.initial_drg_code,
                "final_drg_code": row.drg_code,
                "drg_version": row.drg_version,
                "initial_weight": item.initial_weight,
                "final_weight": item.final_weight,
                "weight_delta": round(item.final_weight - item.initial_weight, 4),
                "finalised_date": item.finalised_date.isoformat() if item.finalised_date else None,
            }
        )

    return {
        "year": year,
        "month": month,
        "total_evaluated": len(audit_encounters),
        "eligible_count": len(eligible_payload),
        "eligible_encounters": eligible_payload,
    }


def run_audit_sampling(
    sample_pct: float = float(AUDIT_SAMPLE_PCT),
    seed: int = RANDOM_SEED,
    year: int | None = None,
    month: int | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    """Select a reproducible random audit sample from eligible grouped encounters."""
    if (year is None) != (month is None):
        raise ValueError("Both 'year' and 'month' must be provided together for monthly sampling.")

    rows = _load_auditable_drg_results()
    rows_by_id = {row.enc_id: row for row in rows}
    audit_encounters = [_to_audit_encounter(row) for row in rows]

    if year is not None and month is not None:
        filtered = filter_monthly_encounters(audit_encounters, year, month)
        selected_ids = select_monthly_audit_sample(
            audit_encounters,
            year=year,
            month=month,
            sample_pct=sample_pct,
            seed=seed,
        )
        eligible_count = len(get_eligible_encounters(filtered))
        total_evaluated = len(filtered)
    else:
        selected_ids = select_audit_sample(
            audit_encounters,
            sample_pct=sample_pct,
            seed=seed,
        )
        eligible_count = len(get_eligible_encounters(audit_encounters))
        total_evaluated = len(audit_encounters)

    persisted_samples: list[AuditSampleModel] = []
    sample_dicts: list[dict[str, Any]] = []

    for enc_id in selected_ids:
        row = rows_by_id[enc_id]
        sample_model = AuditSampleModel(
            enc_id=enc_id,
            audit_year=year,
            audit_month=month,
            sample_pct=sample_pct,
            seed=seed,
            initial_drg_code=row.initial_drg_code,
            final_drg_code=row.drg_code,
            initial_weight=row.initial_weight,
            final_weight=row.final_weight,
        )
        if persist:
            db.session.add(sample_model)
            persisted_samples.append(sample_model)
        else:
            sample_dicts.append(sample_model.to_dict())

    if persist:
        db.session.flush()
        sample_dicts = [s.to_dict() for s in persisted_samples]

    return {
        "year": year,
        "month": month,
        "sample_pct": float(sample_pct),
        "seed": int(seed),
        "total_evaluated": total_evaluated,
        "eligible_count": eligible_count,
        "selected_count": len(selected_ids),
        "selected_enc_ids": selected_ids,
        "samples": sample_dicts,
    }


__all__ = [
    "evaluate_encounter_audit",
    "list_eligible_audit_encounters",
    "run_audit_sampling",
]
