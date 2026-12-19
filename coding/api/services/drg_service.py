"""MS-DRG reference lookup and grouping service reusing coding.grouping and coding.reference."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from sqlalchemy import or_

from coding.api.extensions import db
from coding.api.models.code_set import CodeSetModel
from coding.api.models.drg_reference import DRGReferenceModel
from coding.api.models.drg_result import DRGResultModel
from coding.api.models.encounter import EncounterModel
from coding.api.services.code_set_importer import import_drg_sets
from coding.audit.sample import (
    create_audit_from_drg_result,
    is_eligible_for_audit,
)
from coding.grouping.drg import (
    DRGGroupingError,
    calculate_initial_drg,
    group_final_codes,
)


def _normalize_drg_candidates(drg_code: str) -> set[str]:
    cleaned = drg_code.strip()
    candidates = {cleaned}
    if cleaned.isdigit():
        candidates.add(cleaned.zfill(3))
        candidates.add(str(int(cleaned)))
    return candidates


def ensure_drg_reference_loaded(data_dir: Path | None = None) -> None:
    """Ensure MS-DRG Table 5 text reference rows exist in the database."""
    has_rows = db.session.query(DRGReferenceModel.drg_code).first() is not None
    if not has_rows:
        import_drg_sets(data_dir=data_dir)


def lookup_drg_reference(
    drg_code: str,
    discharge_date: date,
) -> dict[str, Any] | None:
    """Look up an MS-DRG code active on discharge_date from the drg_reference table."""
    if not isinstance(drg_code, str) or not drg_code.strip():
        return None

    ensure_drg_reference_loaded()
    candidates = _normalize_drg_candidates(drg_code)

    row = (
        db.session.query(DRGReferenceModel)
        .join(
            CodeSetModel,
            DRGReferenceModel.code_set_id == CodeSetModel.code_set_id,
        )
        .filter(
            DRGReferenceModel.drg_code.in_(candidates),
            CodeSetModel.system.in_(("DRG", "MS-DRG")),
            CodeSetModel.effective_from <= discharge_date,
            or_(
                CodeSetModel.effective_to.is_(None),
                CodeSetModel.effective_to >= discharge_date,
            ),
        )
        .first()
    )
    if row is None:
        return None
    return row.to_dict()


def db_drg_weight_lookup(drg_code: str, discharge_date: date) -> float | None:
    """Return the MS-DRG relative weight for a DRG code and discharge date from DB."""
    ref = lookup_drg_reference(drg_code, discharge_date)
    if ref is None:
        return None
    return ref["weight"]


def search_drg_references(
    code: str | None = None,
    dos: date | None = None,
    mdc: str | None = None,
    drg_type: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Query MS-DRG reference records from the database with optional filters."""
    ensure_drg_reference_loaded()

    query = db.session.query(DRGReferenceModel).join(
        CodeSetModel,
        DRGReferenceModel.code_set_id == CodeSetModel.code_set_id,
    )

    if code:
        query = query.filter(DRGReferenceModel.drg_code.in_(_normalize_drg_candidates(code)))
    if dos is not None:
        query = query.filter(
            CodeSetModel.effective_from <= dos,
            or_(
                CodeSetModel.effective_to.is_(None),
                CodeSetModel.effective_to >= dos,
            ),
        )
    if mdc:
        query = query.filter(DRGReferenceModel.mdc == mdc.strip().upper())
    if drg_type:
        query = query.filter(DRGReferenceModel.drg_type == drg_type.strip().upper())

    rows = (
        query.order_by(DRGReferenceModel.code_set_id.asc(), DRGReferenceModel.drg_code.asc())
        .limit(limit)
        .all()
    )
    return [row.to_dict() for row in rows]


def group_encounter_record(
    encounter: EncounterModel,
    initial_drg_code: str | None = None,
    finalised_date: date | None = None,
) -> tuple[DRGResultModel, dict[str, Any] | None]:
    """Group a finalised inpatient encounter using coding.grouping.drg.group_final_codes."""
    if encounter.discharge_date is None:
        raise DRGGroupingError("Discharge date is required for MS-DRG grouping.")

    adapted_final_codes = [
        SimpleNamespace(
            encounter_id=encounter.enc_id,
            code=fc.code,
            code_type="ICD-10-CM" if fc.type == "dx" else "ICD-10-PCS",
            seq=fc.seq,
            poa=fc.poa,
        )
        for fc in encounter.final_codes
    ]

    drg_result = group_final_codes(
        enc_id=encounter.enc_id,
        status=encounter.status,
        discharge_date=encounter.discharge_date,
        patient_type=encounter.setting,
        final_codes=adapted_final_codes,
    )

    drg_ref = lookup_drg_reference(drg_result.drg_code, encounter.discharge_date)
    final_weight = drg_ref["weight"] if drg_ref is not None else None
    grouped_at_naive = drg_result.grouped_at.replace(tzinfo=None)
    eff_finalised_date = finalised_date or grouped_at_naive.date()

    initial_weight: float | None = None
    eligible_for_audit: bool | None = None
    cleaned_initial_drg: str | None = None

    if initial_drg_code is not None and str(initial_drg_code).strip():
        cleaned_initial_drg = str(initial_drg_code).strip()
        if cleaned_initial_drg.isdigit():
            cleaned_initial_drg = cleaned_initial_drg.zfill(3)

        audit_enc = create_audit_from_drg_result(
            initial_drg_code=cleaned_initial_drg,
            final_drg_result=drg_result,
            discharge_date=encounter.discharge_date,
            finalised_date=eff_finalised_date,
            weight_lookup=db_drg_weight_lookup,
        )
        initial_weight = audit_enc.initial_weight
        final_weight = audit_enc.final_weight
        eligible_for_audit = is_eligible_for_audit(initial_weight, final_weight)

    drg_model = DRGResultModel(
        enc_id=encounter.enc_id,
        drg_code=drg_result.drg_code,
        drg_version=drg_result.drg_version,
        grouped_at=grouped_at_naive,
        initial_drg_code=cleaned_initial_drg,
        initial_weight=initial_weight,
        final_weight=final_weight,
        eligible_for_audit=eligible_for_audit,
        finalised_date=eff_finalised_date,
    )
    db.session.add(drg_model)
    return drg_model, drg_ref


__all__ = [
    "DRGGroupingError",
    "calculate_initial_drg",
    "db_drg_weight_lookup",
    "ensure_drg_reference_loaded",
    "group_encounter_record",
    "lookup_drg_reference",
    "search_drg_references",
]
