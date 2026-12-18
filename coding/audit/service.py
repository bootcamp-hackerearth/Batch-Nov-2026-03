from decimal import Decimal
from config import CONFIDENCE_THRESHOLD
from datetime import datetime, timezone

from coding.extensions import db
from coding.models.audit import AuditRecordModel

from coding.reference.drg_repository import (
    lookup_drg_from_db,
    DRGLookupError,
)


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)
def select_initial_code(suggestions, code_type):
    """Select a unique highest-confidence candidate."""

    scores = {}

    threshold = Decimal(str(CONFIDENCE_THRESHOLD))

    for item in suggestions:

        if item.type != code_type:
            continue

        confidence = Decimal(str(item.confidence))

        if not confidence.is_finite():
            continue

        if not threshold <= confidence <= 1:
            continue

        previous = scores.get(item.code)

        if previous is None or confidence > previous:
            scores[item.code] = confidence

    if not scores:
        return None

    highest = max(scores.values())

    candidates = [
        code
        for code, confidence in scores.items()
        if confidence == highest
    ]

    if len(candidates) != 1:
        return None

    return candidates[0]

def capture_initial_drg(encounter, suggestions):
    """Capture the initial DRG before coder decisions."""

    # DRG grouping applies only to inpatient encounters.
    if encounter.setting != "inpatient":
        return None

    # Preserve the original audit snapshot.
    existing = db.session.get(
        AuditRecordModel,
        encounter.enc_id
    )

    if existing is not None:
        return existing

    audit = AuditRecordModel(
        enc_id=encounter.enc_id,
        status="pending",
        selected_for_audit=False,
        initial_calculated_at=utc_now()
    )

    db.session.add(audit)

    if encounter.discharge_date is None:
        audit.status = "unassessable"
        audit.reason = "Discharge date is missing."
        return audit

    diagnosis_code = select_initial_code(
        suggestions, "dx"
    )

    procedure_code = select_initial_code(
        suggestions, "px"
    )

    if diagnosis_code is None:
        audit.status = "unassessable"
        audit.reason = (
            "No unique high-confidence initial "
            "diagnosis could be determined."
        )
        return audit

    if procedure_code is None:
        audit.status = "unassessable"
        audit.reason = (
            "No unique high-confidence initial "
            "procedure could be determined."
        )
        return audit

    try:
        result = lookup_drg_from_db(
            diagnosis_code=diagnosis_code,
            procedure_code=procedure_code,
            discharge_date=encounter.discharge_date
        )

        audit.drg_code_set_id = result["drg_code_set_id"]
        audit.initial_drg_code = result["drg_code"]
        audit.initial_weight = result["relative_weight"]
        audit.status = "pending"
        audit.reason = None

    except DRGLookupError as error:
        audit.status = "unassessable"
        audit.reason = str(error)

    return audit

def evaluate_final_drg(encounter, grouping_result):
    """Compare initial and final DRG weights."""

    if encounter.setting != "inpatient":
        return None

    audit = db.session.get(
        AuditRecordModel,
        encounter.enc_id
    )

    # Handle encounters created before audit integration.
    if audit is None:

        audit = AuditRecordModel(
            enc_id=encounter.enc_id,
            status="unassessable",
            reason="Initial DRG snapshot is unavailable.",
            selected_for_audit=False
        )

        db.session.add(audit)

    # Preserve completed audit evaluations.
    if audit.evaluated_at is not None:
        return audit

    audit.evaluated_at = utc_now()

    final_code_set_id = grouping_result["drg_code_set_id"]

    # Both weights must use the same reference version.
    if (
        audit.drg_code_set_id is not None
        and audit.drg_code_set_id != final_code_set_id
    ):
        audit.status = "unassessable"
        audit.reason = "Initial and final DRG versions differ."
        return audit

    audit.drg_code_set_id = final_code_set_id
    audit.final_drg_code = grouping_result["drg_code"]
    audit.final_weight = grouping_result["relative_weight"]

    if (
        audit.initial_drg_code is None
        or audit.initial_weight is None
        or audit.final_weight is None
    ):
        audit.status = "unassessable"

        if not audit.reason:
            audit.reason = (
                "Initial or final DRG weight is unavailable."
            )

        return audit

    audit.weight_delta = (
        audit.final_weight - audit.initial_weight
    )

    if audit.weight_delta > 0:
        audit.status = "eligible"
    else:
        audit.status = "not_eligible"

    audit.reason = None

    return audit
