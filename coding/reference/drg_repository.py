
from datetime import date

from sqlalchemy import select

from coding.extensions import db
from coding.grouping.rules import normalize_code

from coding.models.drg import (
    DRGCodeSetModel,
    DRGCodeModel,
    DRGRuleModel,
)


class DRGLookupError(ValueError):
    """Raised when a valid DRG mapping cannot be found."""


def get_active_drg_code_set(discharge_date):

    if not isinstance(discharge_date, date):
        raise DRGLookupError(
            "A valid discharge date is required."
        )

    statement = select(DRGCodeSetModel).where(
        DRGCodeSetModel.effective_from <= discharge_date,
        DRGCodeSetModel.effective_to >= discharge_date
    )

    code_sets = db.session.execute(
        statement
    ).scalars().all()

    if not code_sets:
        raise DRGLookupError(
            "No DRG reference set available for this discharge date."
        )

    if len(code_sets) > 1:
        raise DRGLookupError(
            "Multiple DRG reference sets match the discharge date."
        )

    return code_sets[0]


def lookup_drg_from_db(
    diagnosis_code,
    procedure_code,
    discharge_date
):

    if not isinstance(diagnosis_code, str):
        raise DRGLookupError(
            "A valid principal diagnosis code is required."
        )

    if not isinstance(procedure_code, str):
        raise DRGLookupError(
            "A valid procedure code is required."
        )

    diagnosis = normalize_code(diagnosis_code)
    procedure = normalize_code(procedure_code)

    if not diagnosis or not procedure:
        raise DRGLookupError(
            "Diagnosis and procedure codes are required."
        )

    code_set = get_active_drg_code_set(
        discharge_date
    )

    rule = db.session.get(
        DRGRuleModel,
        (
            code_set.drg_code_set_id,
            diagnosis,
            procedure
        )
    )

    if rule is None:
        raise DRGLookupError(
            f"No matching DRG grouping rule found for "
            f"{diagnosis} and {procedure} "
            f"in {code_set.version}."
        )

    drg_record = db.session.get(
        DRGCodeModel,
        (
            code_set.drg_code_set_id,
            rule.drg_code
        )
    )

    if drg_record is None:
        raise DRGLookupError(
            "Mapped DRG code is missing from reference data."
        )

    if drg_record.relative_weight is None:
        raise DRGLookupError(
            "Relative weight is unavailable for the mapped DRG."
        )

    return {
        "drg_code_set_id": code_set.drg_code_set_id,
        "drg_code": drg_record.drg_code,
        "drg_version": code_set.version,
        "description": drg_record.description,
        "relative_weight": drg_record.relative_weight
    }


def get_drg_weight(drg_code, discharge_date):

    if not isinstance(drg_code, str):
        raise DRGLookupError("Invalid DRG code.")

    normalized = drg_code.strip()

    if not normalized.isdigit() or len(normalized) > 3:
        raise DRGLookupError("Invalid DRG code.")

    normalized = normalized.zfill(3)

    code_set = get_active_drg_code_set(
        discharge_date
    )

    record = db.session.get(
        DRGCodeModel,
        (
            code_set.drg_code_set_id,
            normalized
        )
    )

    if record is None:
        raise DRGLookupError(
            f"DRG code {normalized} not found."
        )

    if record.relative_weight is None:
        raise DRGLookupError(
            f"Relative weight unavailable for DRG {normalized}."
        )

    return record.relative_weight
