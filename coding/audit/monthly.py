
from datetime import datetime, timezone

from sqlalchemy import select

from coding.extensions import db
from coding.models.audit import AuditRecordModel, AuditRunModel
from coding.models.encounter import EncounterModel

from coding.audit.sample import (
    AuditEncounter,
    select_monthly_audit_sample,
)

from config import AUDIT_SAMPLE_PCT, RANDOM_SEED


class AuditSamplingError(ValueError):
    """Raised when monthly audit sampling cannot be completed."""


def run_monthly_audit(year, month):
    """Select and persist the monthly audit sample."""

    if type(year) is not int or not 1000 <= year <= 9998:
        raise AuditSamplingError("Invalid year.")

    if type(month) is not int or not 1 <= month <= 12:
        raise AuditSamplingError("Month must be between 1 and 12.")

    start_date = datetime(year, month, 1)

    if month == 12:
        end_date = datetime(year + 1, 1, 1)
    else:
        end_date = datetime(year, month + 1, 1)

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    if end_date > now:
        raise AuditSamplingError(
            "Sampling is allowed only for completed months."
        )

    existing = db.session.get(
        AuditRunModel,
        (year, month)
    )

    if existing is not None:
        return existing

    encounters = db.session.execute(
        select(EncounterModel)
        .where(
            EncounterModel.setting == "inpatient",
            EncounterModel.status == "final",
            EncounterModel.finalised_at >= start_date,
            EncounterModel.finalised_at < end_date
        )
        .order_by(EncounterModel.enc_id)
        .with_for_update()
    ).scalars().all()

    eligible_records = []
    candidates = []

    for encounter in encounters:

        audit = db.session.get(
            AuditRecordModel,
            encounter.enc_id
        )

        if audit is None or audit.evaluated_at is None:
            raise AuditSamplingError(
                "Monthly sampling requires all finalised "
                "inpatient encounters to be evaluated."
            )

        if audit.status == "pending":
            raise AuditSamplingError(
                "Pending audit evaluations exist."
            )

        if audit.status != "eligible":
            continue

        if (
            audit.initial_weight is None
            or audit.final_weight is None
            or audit.final_weight <= audit.initial_weight
        ):
            raise AuditSamplingError(
                "Inconsistent eligible audit record."
            )

        eligible_records.append(audit)

        candidates.append(
            AuditEncounter(
                enc_id=encounter.enc_id,
                initial_weight=audit.initial_weight,
                final_weight=audit.final_weight,
                finalised_date=encounter.finalised_at.date()
            )
        )

    selected_ids = set(
        select_monthly_audit_sample(
            encounters=candidates,
            year=year,
            month=month,
            sample_pct=AUDIT_SAMPLE_PCT,
            seed=RANDOM_SEED
        )
    )

    for audit in eligible_records:

        if audit.enc_id in selected_ids:
            audit.selected_for_audit = True
            audit.selected_at = now

    audit_run = AuditRunModel(
        year=year,
        month=month,
        eligible_count=len(eligible_records),
        selected_count=len(selected_ids),
        sample_pct=AUDIT_SAMPLE_PCT,
        random_seed=RANDOM_SEED,
        created_at=now
    )

    db.session.add(audit_run)
    db.session.flush()

    return audit_run
