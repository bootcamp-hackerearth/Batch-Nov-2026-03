import random
import logging
from dataclasses import dataclass
from datetime import date

logger = logging.getLogger(__name__)


@dataclass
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