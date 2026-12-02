from dataclasses import dataclass
from typing import Callable, List, Optional

VALID_POA = {"Y", "N", "U", "W"}


class FinalisationError(ValueError):
    """Raised when an encounter fails a mandatory pre-finalisation rule."""
    pass


@dataclass
class FinalCode:
    encounter_id: str
    code: str
    code_type: str             # "ICD-10-CM" or "ICD-10-PCS"
    seq: int                   # 1 = Principal Diagnosis, 2+ = Secondary
    poa: Optional[str] = None  # "Y", "N", "U", "W"
    is_principal: bool = False


def validate_finalisation(
    encounter,
    suggestions: List,
    queries: List,
    final_codes: List[FinalCode],
    code_validator: Optional[Callable[[str, str], bool]] = None,
) -> None:
    """
    TODO: Implement F-05 validation rules (R-04, R-05, R-06):
    1. Ensure final_codes is not empty for encounter.id
    2. Block if any query for encounter.id is unresolved (status != "closed")
    3. Block if any suggestion for encounter.id is still "pending"
    4. If code_validator is provided, check each code against encounter.dos
    5. Ensure sequence numbers start at 1 and have no duplicates
    6. Ensure exactly ONE principal diagnosis (ICD-10-CM) exists and has seq == 1
    7. If encounter.patient_type == "inpatient", check every diagnosis has poa in VALID_POA
    """
    pass   
 

def finalise_encounter(
        encounter,
        suggestions: List,
        queries: List,
        final_codes: List[FinalCode],
        code_validator: Optional[Callable[[str, str], bool]] = None,
    ):
        """
        TODO:
        1. Call validate_finalisation(...)
        2. Update encounter.status = "final"
        3. Return encounter
        """
        pass