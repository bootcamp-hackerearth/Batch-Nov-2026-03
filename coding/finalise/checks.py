from dataclasses import dataclass
from typing import Any, Callable, List, Optional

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


def _get_field(item: Any, *keys: str) -> Any:
    """Safely read a field from either a dict or an object across candidate key names."""
    for key in keys:
        if isinstance(item, dict) and key in item:
            return item[key]
        if hasattr(item, key):
            return getattr(item, key)
    return None


def validate_finalisation(
    encounter,
    suggestions: List,
    queries: List,
    final_codes: List[FinalCode],
    code_validator: Optional[Callable[[str, str], bool]] = None,
) -> None:
    """Validate all F-05 finalisation rules (R-04, R-05, R-06) for an encounter."""
    enc_id = _get_field(encounter, "enc_id", "id")

    # 1. Ensure at least one FinalCode exists for this encounter
    encounter_codes: List[FinalCode] = [
        fc for fc in final_codes if fc.encounter_id == enc_id
    ]

    if len(encounter_codes) == 0:
        raise FinalisationError(
            f"Encounter '{enc_id}' has no final codes assigned."
        )

    # 2. Block finalisation if any clinician query for this encounter is still unresolved (R-04 / T-02)
    # Member 3's Query uses `enc_id` and `status` ("open", "answered", "escalated", "closed")
    for query in queries:
        q_enc_id = _get_field(query, "enc_id", "encounter_id")
        q_status = _get_field(query, "status")
        if q_enc_id == enc_id and q_status != "closed":
            raise FinalisationError(
                f"Encounter '{enc_id}' has an unresolved query with status '{q_status}'."
            )

    # 3. Block finalisation if any code suggestion for this encounter is still pending review (R-04)
    # Member 2's generate_suggestions() returns dicts with keys "enc_id" and "status"
    for suggestion in suggestions:
        s_enc_id = _get_field(suggestion, "enc_id", "encounter_id")
        s_status = _get_field(suggestion, "status")
        if s_enc_id == enc_id and s_status in ("pending", "queried"):
            raise FinalisationError(
                f"Encounter '{enc_id}' still has a pending suggestion awaiting coder review."
            )

    # 4. If a code validator is provided, verify each normalised code is valid for the date of service
    if code_validator is not None:
        for fc in encounter_codes:
            normalized_code = fc.code.replace(".", "").strip().upper()
            if not code_validator(normalized_code, encounter.dos):
                raise FinalisationError(
                    f"Code '{fc.code}' is not valid for date of service '{encounter.dos}'."
                )

    # 5. Filter diagnoses and ensure strictly one principal diagnosis sits at seq == 1 (R-05 / T-08)
    diagnoses: List[FinalCode] = [
        fc for fc in encounter_codes if fc.code_type == "ICD-10-CM"
    ]

    principal_diagnoses: List[FinalCode] = [
        dx for dx in diagnoses if dx.seq == 1 or dx.is_principal
    ]

    if len(principal_diagnoses) == 0:
        raise FinalisationError(
            f"Encounter '{enc_id}' must have one principal diagnosis (ICD-10-CM) at seq 1."
        )
    if len(principal_diagnoses) > 1:
        raise FinalisationError(
            f"Encounter '{enc_id}' has multiple principal diagnoses; only one is allowed."
        )
    if principal_diagnoses[0].seq != 1:
        raise FinalisationError(
            f"Principal diagnosis '{principal_diagnoses[0].code}' must be sequenced first at seq 1."
        )

    # 6. Ensure sequence numbers start at 1 and contain no duplicates. Check
    # principal diagnosis count first so duplicate seq=1 diagnoses report T-08.
    seen_seqs = set()
    for fc in encounter_codes:
        if fc.seq < 1:
            raise FinalisationError(
                f"Invalid sequence number {fc.seq} for code '{fc.code}'; sequence must start at 1."
            )
        if fc.seq in seen_seqs:
            raise FinalisationError(
                f"Duplicate sequence number {fc.seq} found on encounter '{enc_id}'."
            )
        seen_seqs.add(fc.seq)

    if 1 not in seen_seqs:
        raise FinalisationError(
            f"Sequence numbers for encounter '{enc_id}' must start at 1."
        )

    # 7. For inpatient encounters, every diagnosis must have a valid POA indicator (R-06 / T-07)
    patient_type = _get_field(encounter, "patient_type", "setting")
    if isinstance(patient_type, str) and patient_type.lower() == "inpatient":
        for dx in diagnoses:
            if dx.poa not in VALID_POA:
                raise FinalisationError(
                    f"Inpatient diagnosis '{dx.code}' requires a valid POA indicator (Y, N, U, W)."
                )


def finalise_encounter(
    encounter,
    suggestions: List,
    queries: List,
    final_codes: List[FinalCode],
    code_validator: Optional[Callable[[str, str], bool]] = None,
):
    """Validate finalisation rules, mark the encounter as 'final', and return it."""
    validate_finalisation(
        encounter=encounter,
        suggestions=suggestions,
        queries=queries,
        final_codes=final_codes,
        code_validator=code_validator,
    )
    encounter.status = "final"
    return encounter
