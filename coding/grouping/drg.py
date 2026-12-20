import logging
from coding.grouping.rules import lookup_drg, lookup_single_dx, release_for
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
            drg_version = release_for(discharge_date)
            drg_code = lookup_drg(
                diagnosis_code,
                procedure_code,
                discharge_date
            )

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
    final_codes: list
) -> DRGResult:
    """Group an encounter using its finalised medical codes."""

    validate_encounter_status(status)
    validate_patient_type(patient_type)

    # Never infer absence of complications from just the first code.
    if len(final_codes) == 1:
        item = final_codes[0]
        if (item.encounter_id == enc_id and item.code_type == "ICD-10-CM"
                and item.seq == 1 and getattr(item, "is_principal", True)
                and isinstance(item.code, str) and isinstance(discharge_date, date)):
            drg = lookup_single_dx(item.code, discharge_date)
            if drg:
                return create_drg_result(enc_id, drg, release_for(discharge_date))

    diagnosis_code, procedure_code = extract_grouping_codes(
        enc_id,
        final_codes
    )

    return group_encounter(
        enc_id=enc_id,
        status=status,
        discharge_date=discharge_date,
        patient_type=patient_type,
        diagnosis_code=diagnosis_code,
        procedure_code=procedure_code
    )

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