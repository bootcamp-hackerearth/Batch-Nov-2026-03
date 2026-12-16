import math
import random
import logging
from pathlib import Path
from dataclasses import dataclass
from datetime import date
from typing import Callable

logger = logging.getLogger(__name__)


@dataclass
class AuditEncounter:
    enc_id: str
    initial_weight: float
    final_weight: float

    def __post_init__(self) -> None:
        if self.initial_weight < 0:
            raise ValueError(
                "Initial DRG weight cannot be negative."
            )

        if self.final_weight < 0:
            raise ValueError(
                "Final DRG weight cannot be negative."
            )
    finalised_date: date | None = None

def is_eligible_for_audit(
    initial_weight: float,
    final_weight: float
) -> bool:
    """Check whether an encounter is eligible for audit."""

    return final_weight > initial_weight
def get_eligible_encounters(
    encounters: list[AuditEncounter]
) -> list[AuditEncounter]:
    """Return encounters eligible for upcoding audit."""

    eligible = []

    for encounter in encounters:
        if is_eligible_for_audit(
            encounter.initial_weight,
            encounter.final_weight
        ):
            eligible.append(encounter)

    return eligible
def select_audit_sample(
    encounters: list[AuditEncounter],
    sample_pct: float = 10.0,
    seed: int = 42
) -> list[str]:
    """Randomly select eligible encounter IDs for audit."""

    logger.info("Total encounters received: %d", len(encounters))

    if not 0 <= sample_pct <= 100:
        logger.warning("Invalid sample percentage: %s", sample_pct)
        raise ValueError(
            "Sample percentage must be between 0 and 100."
        )

    eligible = get_eligible_encounters(encounters)

    logger.info("Eligible encounters: %d", len(eligible))

    sample_size = int(len(eligible) * sample_pct / 100)

    rng = random.Random(seed)
    selected = rng.sample(eligible, sample_size)

    logger.info("Selected encounters: %d", len(selected))

    return [encounter.enc_id for encounter in selected]

def filter_monthly_encounters(
    encounters: list[AuditEncounter],
    year: int,
    month: int
) -> list[AuditEncounter]:
    """Return encounters finalised in the given month."""

    if not 1 <= month <= 12:
        raise ValueError("Month must be between 1 and 12.")

    monthly_encounters = []

    for encounter in encounters:
        if encounter.finalised_date is None:
            raise ValueError(
                f"Missing finalisation date for {encounter.enc_id}"
            )

        if (
            encounter.finalised_date.year == year
            and encounter.finalised_date.month == month
        ):
            monthly_encounters.append(encounter)

    return monthly_encounters
def select_monthly_audit_sample(
    encounters: list[AuditEncounter],
    year: int,
    month: int,
    sample_pct: float = 10.0,
    seed: int = 42
) -> list[str]:
    """Select the monthly upcoding audit sample."""

    monthly_encounters = filter_monthly_encounters(
        encounters, year, month
    )

    return select_audit_sample(
        monthly_encounters, sample_pct, seed
    )
def create_audit_encounter(
    enc_id: str,
    initial_drg_code: str,
    final_drg_code: str,
    discharge_date: date,
    finalised_date: date,
    weight_lookup: Callable[[str, date], float | None]
) -> AuditEncounter:
    """Create an audit encounter using reference DRG weights."""

    initial_weight = weight_lookup(
        initial_drg_code, discharge_date
    )

    final_weight = weight_lookup(
        final_drg_code, discharge_date
    )

    validate_drg_weight(initial_weight)
    validate_drg_weight(final_weight)

    return AuditEncounter(
        enc_id=enc_id,
        initial_weight=initial_weight,
        final_weight=final_weight,
        finalised_date=finalised_date
    )
def validate_drg_weight(weight: float | None) -> None:
    """Ensure the DRG reference weight is valid."""

    if weight is None:
        raise ValueError("DRG reference weight is missing.")

    if not isinstance(weight, (int, float)) or isinstance(weight, bool):
        raise ValueError("DRG weight must be numeric.")

    if not math.isfinite(weight) or weight < 0:
        raise ValueError("DRG weight must be finite and non-negative.")
def create_audit_from_drg_result(
    initial_drg_code: str,
    final_drg_result,
    discharge_date: date,
    finalised_date: date,
    weight_lookup: Callable[[str, date], float | None]
) -> AuditEncounter:
    """Create an audit record from the final DRG result."""

    return create_audit_encounter(
        enc_id=final_drg_result.enc_id,
        initial_drg_code=initial_drg_code,
        final_drg_code=final_drg_result.drg_code,
        discharge_date=discharge_date,
        finalised_date=finalised_date,
        weight_lookup=weight_lookup
    )


def build_drg_weight_lookup(drg_sets):
    """Create a weight lookup function using loaded DRG reference data."""

    from coding.reference.drg_loader import DRGSet

    def weight_lookup(
        drg_code: str,
        discharge_date: date
    ) -> float | None:

        code_obj = DRGSet.lookup_by_dos(
            drg_sets,
            drg_code,
            discharge_date
        )

        if code_obj is None or code_obj.Weight is None:
            logger.warning("DRG reference weight unavailable.")
            return None

        logger.debug("DRG reference weight retrieved successfully.")

        return code_obj.Weight

    return weight_lookup


def group_and_check_audit(
    enc_id: str,
    status: str,
    patient_type: str,
    discharge_date: date,
    finalised_date: date,
    final_codes: list,
    initial_drg_code: str,
    weight_lookup: Callable[[str, date], float | None]
) -> dict:
    """Group finalised codes and evaluate audit eligibility."""

    from coding.grouping.drg import group_final_codes

    final_drg = group_final_codes(
        enc_id=enc_id,
        status=status,
        discharge_date=discharge_date,
        patient_type=patient_type,
        final_codes=final_codes
    )

    audit = create_audit_from_drg_result(
        initial_drg_code=initial_drg_code,
        final_drg_result=final_drg,
        discharge_date=discharge_date,
        finalised_date=finalised_date,
        weight_lookup=weight_lookup
    )

    return {
        "enc_id": enc_id,
        "initial_drg_code": initial_drg_code,
        "final_drg_code": final_drg.drg_code,
        "drg_version": final_drg.drg_version,
        "grouped_at": final_drg.grouped_at.isoformat(),
        "finalised_date": finalised_date.isoformat(),
        "initial_weight": audit.initial_weight,
        "final_weight": audit.final_weight,
        "eligible_for_audit": is_eligible_for_audit(
            audit.initial_weight,
            audit.final_weight
        )
    }

def get_reference_weight_lookup():
    from coding.reference.drg_loader import load_drg

    data_dir = Path(__file__).resolve().parents[2] / "data"
    drg_sets = load_drg(data_dir)

    return build_drg_weight_lookup(drg_sets)