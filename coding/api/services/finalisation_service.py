"""Encounter finalisation service reusing coding.finalise.checks."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from coding.api.extensions import db
from coding.api.models.encounter import EncounterModel
from coding.api.models.final_code import FinalCodeModel
from coding.api.models.query import QueryModel
from coding.api.models.suggestion import SuggestionModel
from coding.api.services.code_validation_service import (
    normalize_code,
    normalize_system,
    validate_code_for_dos,
)
from coding.finalise.checks import (
    FinalCode,
    FinalisationError,
    finalise_encounter as run_finalisation_checks,
)


def finalise_encounter_record(
    encounter: EncounterModel,
    submitted_codes: list[dict[str, Any]],
) -> list[FinalCodeModel]:
    """Validate all F-05 / R-04 / R-05 / R-06 rules and persist FinalCodeModel rows."""
    if encounter.dos is None:
        raise FinalisationError("Encounter DOS is required before finalisation.")

    if not isinstance(submitted_codes, list) or len(submitted_codes) == 0:
        raise FinalisationError("At least one code is required to finalise an encounter.")

    suggestions = (
        db.session.query(SuggestionModel)
        .filter_by(enc_id=encounter.enc_id)
        .all()
    )
    queries = (
        db.session.query(QueryModel)
        .filter_by(enc_id=encounter.enc_id)
        .all()
    )

    # Also block 'queried' suggestions (in addition to checks.py blocking 'pending')
    queried_suggestions = [s for s in suggestions if s.status == "queried"]
    if queried_suggestions:
        raise FinalisationError(
            f"Encounter '{encounter.enc_id}' still has {len(queried_suggestions)} "
            "queried suggestion(s) awaiting review."
        )

    domain_final_codes: list[FinalCode] = []
    validated_meta: list[tuple[FinalCode, str, str]] = []
    code_type_by_normalized: dict[str, str] = {}

    for idx, item in enumerate(submitted_codes, start=1):
        if not isinstance(item, dict):
            raise FinalisationError("Each code entry must be a JSON object.")

        raw_code = item.get("code")
        raw_type = item.get("type") or item.get("system")
        raw_poa = item.get("poa")
        raw_seq = item.get("seq", idx)
        raw_is_principal = item.get("is_principal")

        if not isinstance(raw_code, str) or not raw_code.strip():
            raise FinalisationError("Each code entry must include a non-empty 'code'.")

        try:
            canonical_system, short_type = normalize_system(str(raw_type or ""))
        except ValueError as exc:
            raise FinalisationError(str(exc)) from exc

        if isinstance(raw_seq, bool) or not isinstance(raw_seq, int):
            raise FinalisationError(f"Sequence number for code '{raw_code}' must be an integer.")

        poa_val: str | None = None
        if raw_poa is not None:
            if not isinstance(raw_poa, str) or not raw_poa.strip():
                raise FinalisationError(f"Invalid POA indicator for code '{raw_code}'.")
            poa_val = raw_poa.strip().upper()

        if short_type == "px" and poa_val is not None:
            raise FinalisationError("POA is not applicable to procedure codes.")

        validation = validate_code_for_dos(
            code=raw_code,
            system_or_type=canonical_system,
            dos=encounter.dos,
            require_billable=True,
        )
        if not validation["valid"]:
            raise FinalisationError(validation["reason"])

        normalized = validation["normalized_code"]
        code_type_by_normalized[normalized] = canonical_system

        if raw_is_principal is None:
            is_principal = short_type == "dx" and raw_seq == 1
        elif isinstance(raw_is_principal, bool):
            is_principal = raw_is_principal
        else:
            raise FinalisationError("'is_principal' must be a boolean if provided.")

        if is_principal and short_type != "dx":
            raise FinalisationError("Only a diagnosis (ICD-10-CM) code can be marked as principal.")

        fc = FinalCode(
            encounter_id=encounter.enc_id,
            code=normalized,
            code_type=canonical_system,
            seq=raw_seq,
            poa=poa_val,
            is_principal=is_principal,
        )
        domain_final_codes.append(fc)
        validated_meta.append((fc, short_type, validation["code_set_id"]))

    def _dos_code_validator(norm_code: str, _dos_str: str) -> bool:
        sys_name = code_type_by_normalized.get(normalize_code(norm_code))
        if not sys_name:
            return False
        res = validate_code_for_dos(
            code=norm_code,
            system_or_type=sys_name,
            dos=encounter.dos,
            require_billable=True,
        )
        return bool(res["valid"])

    encounter_proxy = SimpleNamespace(
        enc_id=encounter.enc_id,
        dos=encounter.dos.isoformat(),
        patient_type=encounter.setting,
        status=encounter.status,
    )

    # In the REST API workflow, clinician-answered queries ('answered') satisfy query
    # resolution while 'open' and 'escalated' queries remain unresolved and block finalisation.
    queries_for_checks = [
        SimpleNamespace(
            query_id=q.query_id,
            enc_id=q.enc_id,
            status="closed" if q.status == "answered" else q.status,
        )
        for q in queries
    ]

    run_finalisation_checks(
        encounter=encounter_proxy,
        suggestions=suggestions,
        queries=queries_for_checks,
        final_codes=domain_final_codes,
        code_validator=_dos_code_validator,
    )

    for q in queries:
        if q.status == "answered":
            q.status = "closed"

    persisted_codes: list[FinalCodeModel] = []
    for fc, short_type, code_set_id in validated_meta:
        row = FinalCodeModel(
            enc_id=encounter.enc_id,
            seq=fc.seq,
            code=fc.code,
            code_set_id=code_set_id,
            type=short_type,
            poa=fc.poa,
            is_principal=fc.is_principal,
        )
        db.session.add(row)
        persisted_codes.append(row)

    encounter.status = encounter_proxy.status
    return persisted_codes


__all__ = ["FinalisationError", "finalise_encounter_record"]
