from typing import Callable, Optional
from dataclasses import dataclass
from datetime import datetime, timezone
from datetime import date
from coding.reference.drg_table import get_fiscal_year


class DRGGroupingError(Exception):
    """Raised when DRG grouping cannot be completed."""
    pass


@dataclass
class DRGResult:
    """Stores the result of DRG grouping."""

    enc_id: str
    drg_code: str
    drg_version: str
    grouped_at: datetime


def validate_encounter_status(status: str) -> None:
    """Ensure the encounter is finalised before grouping."""

    if status != "final":
        raise DRGGroupingError(
            "Encounter must be finalised before DRG grouping."
        )
def validate_patient_type(patient_type: str) -> None:
    """Ensure DRG grouping is performed only for inpatient encounters."""
    if patient_type.strip().lower() != "inpatient":
        raise DRGGroupingError(
            "MS-DRG grouping is applicable only to inpatient encounters."
        )


def create_drg_result(
    enc_id: str,
    drg_code: str,
    drg_version: str
) -> DRGResult:
    """Create a DRG result with the current UTC timestamp."""

    return DRGResult(
        enc_id=enc_id,
        drg_code=drg_code,
        drg_version=drg_version,
        grouped_at=datetime.now(timezone.utc)
    )
def group_encounter(
    enc_id: str,
    status: str,
    discharge_date: date,
    *,
    patient_type: str,
    grouper: Optional[Callable[[str, date], str]] = None
) -> DRGResult:
    """Group a finalised inpatient encounter into a DRG."""

    validate_encounter_status(status)
    validate_patient_type(patient_type)

    fiscal_year = get_fiscal_year(discharge_date)

    if grouper is None:
        raise DRGGroupingError(
            f"DRG grouping logic for FY{fiscal_year} "
            "is not yet available."
        )

    drg_code = grouper(enc_id, discharge_date)

    if not drg_code or not drg_code.strip():
        raise DRGGroupingError(
            "No valid DRG code was returned."
        )

    return create_drg_result(
        enc_id,
        drg_code,
        f"FY{fiscal_year}"
    )