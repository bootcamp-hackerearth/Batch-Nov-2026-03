import logging
from coding.grouping.rules import MSDRGrouper, lookup_drg
from typing import Callable, Optional
from dataclasses import dataclass
from datetime import datetime, timezone
from datetime import date
from coding.reference.drg_table import get_fiscal_year

logger = logging.getLogger(__name__)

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
        logger.warning(
            "DRG grouping rejected: encounter is not finalised."
        )
        raise DRGGroupingError(
            "Encounter must be finalised before DRG grouping."
        )

def validate_patient_type(patient_type: str) -> None:
    """Ensure DRG grouping is performed only for inpatient encounters."""

    if patient_type.strip().lower() != "inpatient":
        logger.warning(
            "DRG grouping rejected: encounter is not inpatient."
        )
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
    grouper: Optional[Callable[[str, date], str]] = None,
    diagnosis_code: Optional[str] = None,
    procedure_code: Optional[str] = None
) -> DRGResult:
    """Group a finalised inpatient encounter into a DRG."""

    logger.info("Starting DRG grouping.")

    validate_encounter_status(status)
    validate_patient_type(patient_type)

    fiscal_year = get_fiscal_year(discharge_date)
    drg_version = f"FY{fiscal_year}"

    logger.info("Selected fiscal year: %s", fiscal_year)

    if grouper is not None:
        drg_code = grouper(enc_id, discharge_date)

    elif diagnosis_code and procedure_code:
        try:
            drg_code = lookup_drg(
                diagnosis_code,
                procedure_code,
                discharge_date
            )
            period = "OCT" if discharge_date.month >= 10 else "APR"
            drg_version = f"FY{fiscal_year}-{period}"

        except ValueError as exc:
            logger.warning("DRG grouping rule lookup failed.")
            raise DRGGroupingError(str(exc)) from exc

    else:
        logger.warning(
            "DRG grouping logic unavailable for FY%s.",
            fiscal_year
        )
        raise DRGGroupingError(
            f"DRG grouping logic for FY{fiscal_year} "
            "is not yet available."
        )

    if not drg_code or not drg_code.strip():
        logger.warning(
            "DRG grouping failed: no valid DRG code returned."
        )
        raise DRGGroupingError(
            "No valid DRG code was returned."
        )

    logger.info(
        "DRG grouping completed successfully. Version: %s",
        drg_version
    )

    return create_drg_result(
        enc_id,
        drg_code,
        drg_version
    )

def extract_all_grouping_codes(enc_id: str, final_codes: list) -> tuple[str, list[str], list[str]]:
    """Return principal diagnosis, secondary diagnoses, and all procedures."""
    items = [item for item in final_codes if item.encounter_id == enc_id]
    diagnoses = [item for item in items if item.code_type == "ICD-10-CM"]
    principal = [item for item in diagnoses if item.seq == 1]
    if len(principal) != 1:
        raise DRGGroupingError("Exactly one principal diagnosis is required.")
    secondary = [item.code for item in diagnoses if item.seq != 1]
    procedures = [item.code for item in items if item.code_type == "ICD-10-PCS"]
    return principal[0].code, secondary, procedures


def extract_grouping_codes(
    enc_id: str,
    final_codes: list
) -> tuple[str, str]:
    """Extract principal diagnosis and procedure for demo grouping."""

    encounter_codes = [
        item for item in final_codes
        if item.encounter_id == enc_id
    ]

    diagnoses = [
        item.code for item in encounter_codes
        if item.code_type == "ICD-10-CM"
        and item.seq == 1
    ]

    procedures = [
        item.code for item in encounter_codes
        if item.code_type == "ICD-10-PCS"
    ]

    if len(diagnoses) != 1:
        logger.warning(
            "Grouping rejected: exactly one principal diagnosis required."
        )
        raise DRGGroupingError(
            "Exactly one principal diagnosis is required."
        )

    if len(procedures) != 1:
        logger.warning(
            "Demo grouping rejected: exactly one procedure required."
        )
        raise DRGGroupingError(
            "Demo grouping requires exactly one procedure."
        )

    logger.info("Grouping codes extracted successfully.")

    return diagnoses[0], procedures[0]


def group_final_codes(
    enc_id: str,
    status: str,
    discharge_date: date,
    patient_type: str,
    final_codes: list,
    *, claim_context: Optional[dict] = None,
) -> DRGResult:
    """Group an encounter using its finalised medical codes."""

    validate_encounter_status(status)
    validate_patient_type(patient_type)

    principal_dx, secondary, procedures = extract_all_grouping_codes(enc_id, final_codes)
    principal = next(item for item in final_codes if item.encounter_id == enc_id and item.code_type == "ICD-10-CM" and item.seq == 1)
    secondary_items = [item for item in final_codes if item.encounter_id == enc_id and item.code_type == "ICD-10-CM" and item.seq != 1]
    try:
        drg_code = MSDRGrouper().group(
            principal_dx, secondary, procedures, discharge_date,
            diagnosis_poa=getattr(principal, "poa", None),
            secondary_poa=[getattr(item, "poa", None) for item in secondary_items],
            **(claim_context or {}),
        )
    except ValueError as exc:
        raise DRGGroupingError(str(exc)) from exc
    period = "OCT" if discharge_date.month >= 10 else "APR"
    return create_drg_result(enc_id, drg_code, f"FY{get_fiscal_year(discharge_date)}-{period}")

def calculate_initial_drg(
    discharge_date: date,
    patient_type: str,
    diagnosis_code: str,
    procedure_code: str
) -> str:
    """Calculate a provisional DRG using selected suggested codes."""

    logger.info("Starting initial DRG calculation.")

    validate_patient_type(patient_type)

    if not diagnosis_code or not procedure_code:
        raise DRGGroupingError(
            "Initial diagnosis and procedure codes are required."
        )

    try:
        drg_code = lookup_drg(
            diagnosis_code,
            procedure_code,
            discharge_date
        )

    except ValueError as exc:
        logger.warning("Initial DRG calculation failed.")
        raise DRGGroupingError(str(exc)) from exc

    logger.info("Initial DRG calculation completed successfully.")

    return drg_code
