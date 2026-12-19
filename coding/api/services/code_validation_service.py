"""Shared ICD-10-CM / ICD-10-PCS code validation service backed by MySQL."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import or_

from coding.api.extensions import db
from coding.api.models.code import CodeModel
from coding.api.models.code_set import CodeSetModel
from coding.reference.load_code_sets import Code, CodeSet, InvalidCodeDateError

_SYSTEM_TO_CANONICAL = {
    "dx": ("ICD-10-CM", "dx"),
    "icd10cm": ("ICD-10-CM", "dx"),
    "icd-10-cm": ("ICD-10-CM", "dx"),
    "px": ("ICD-10-PCS", "px"),
    "icd10pcs": ("ICD-10-PCS", "px"),
    "icd-10-pcs": ("ICD-10-PCS", "px"),
    "drg": ("DRG", "drg"),
    "ms-drg": ("DRG", "drg"),
}

_CANONICAL_ALIASES = {
    "ICD-10-CM": ("ICD-10-CM", "ICD10CM"),
    "ICD-10-PCS": ("ICD-10-PCS", "ICD10PCS"),
    "DRG": ("DRG", "MS-DRG"),
}

_ICD10_SYSTEM_VALUES = ("ICD-10-CM", "ICD10CM", "ICD-10-PCS", "ICD10PCS")

# Cache populated CodeSet objects by (engine_id, code_set_id, row_count)
# to avoid reloading ~170k MySQL code rows on every suggestion request.
_CODE_SET_CACHE: dict[tuple[int, str, int], CodeSet] = {}


def clear_code_set_cache() -> None:
    """Clear the in-memory CodeSet cache."""
    _CODE_SET_CACHE.clear()


def normalize_code(code: str) -> str:
    """Normalize an ICD-10 code by stripping whitespace/dots and uppercasing."""
    return code.strip().replace(".", "").upper()


def normalize_system(system_or_type: str) -> tuple[str, str]:
    """Return (canonical_system, short_type) for dx/px/ICD-10-CM/ICD-10-PCS."""
    if not isinstance(system_or_type, str) or not system_or_type.strip():
        raise ValueError("Code system or type is required (e.g. 'ICD-10-CM', 'ICD-10-PCS', 'dx', 'px').")
    key = system_or_type.strip().lower()
    if key not in _SYSTEM_TO_CANONICAL:
        raise ValueError(
            f"Unsupported code system/type '{system_or_type}'. "
            "Expected 'ICD-10-CM', 'ICD-10-PCS', 'dx', or 'px'."
        )
    return _SYSTEM_TO_CANONICAL[key]


def system_aliases(canonical_system: str) -> tuple[str, ...]:
    """Return accepted DB system values matching a canonical code system."""
    return _CANONICAL_ALIASES.get(canonical_system, (canonical_system,))


def get_active_code_set_models(
    dos: date,
    system_or_type: str | None = None,
) -> list[CodeSetModel]:
    """Query CodeSetModel rows effective on the given Date of Service."""
    query = db.session.query(CodeSetModel).filter(
        CodeSetModel.effective_from <= dos,
        or_(
            CodeSetModel.effective_to.is_(None),
            CodeSetModel.effective_to >= dos,
        ),
    )
    if system_or_type is not None:
        canonical_system, _ = normalize_system(system_or_type)
        query = query.filter(CodeSetModel.system.in_(system_aliases(canonical_system)))

    return query.order_by(CodeSetModel.effective_from.desc(), CodeSetModel.code_set_id.asc()).all()


def build_active_code_sets_from_db(
    dos: date,
    system_or_type: str | None = None,
) -> dict[str, CodeSet]:
    """Load DOS-active ICD-10 CodeSet objects from the database for rules/evidence matching."""
    active_models = get_active_code_set_models(dos=dos, system_or_type=system_or_type)
    if system_or_type is None:
        active_models = [cs for cs in active_models if cs.system in _ICD10_SYSTEM_VALUES]
    if not active_models:
        return {}

    engine_id = id(db.engine)
    loaded: dict[str, CodeSet] = {}

    for cs_model in active_models:
        row_count = (
            db.session.query(CodeModel.code)
            .filter_by(code_set_id=cs_model.code_set_id)
            .count()
        )
        cache_key = (engine_id, cs_model.code_set_id, row_count)
        cached = _CODE_SET_CACHE.get(cache_key)
        if cached is not None:
            loaded[cs_model.code_set_id] = cached
            continue

        try:
            canonical_system, _ = normalize_system(cs_model.system)
        except ValueError:
            canonical_system = cs_model.system

        eff_to = cs_model.effective_to or date.max
        code_set = CodeSet(
            code_set_id=cs_model.code_set_id,
            system=canonical_system,
            version=cs_model.version,
            effective_from=cs_model.effective_from,
            effective_to=eff_to,
        )

        rows = (
            db.session.query(
                CodeModel.code,
                CodeModel.description,
                CodeModel.billable,
            )
            .filter_by(code_set_id=cs_model.code_set_id)
            .all()
        )
        for code_val, desc, billable in rows:
            code_set.add_code(code_val, desc, bool(billable))

        _CODE_SET_CACHE[cache_key] = code_set
        loaded[cs_model.code_set_id] = code_set

    return loaded


def validate_code_for_dos(
    code: str,
    system_or_type: str,
    dos: date,
    require_billable: bool = True,
) -> dict[str, Any]:
    """Validate an ICD-10-CM or ICD-10-PCS code against DB code sets for a DOS."""
    if not isinstance(code, str) or not code.strip():
        raise ValueError("Code must be a non-empty string.")

    canonical_system, short_type = normalize_system(system_or_type)
    raw_code = code.strip()
    normalized = normalize_code(raw_code)

    active_sets = get_active_code_set_models(dos=dos, system_or_type=canonical_system)
    if not active_sets:
        return {
            "valid": False,
            "billable": False,
            "code": raw_code,
            "normalized_code": normalized,
            "system": canonical_system,
            "type": short_type,
            "dos": dos.isoformat(),
            "code_set_id": None,
            "version": None,
            "description": None,
            "effective_from": None,
            "effective_to": None,
            "reason": f"No active {canonical_system} code set found for DOS {dos.isoformat()}.",
        }

    candidate_codes = {normalized, raw_code.upper()}
    for cs_model in active_sets:
        code_model = (
            db.session.query(CodeModel)
            .filter(
                CodeModel.code_set_id == cs_model.code_set_id,
                CodeModel.code.in_(candidate_codes),
            )
            .first()
        )
        if code_model is None:
            continue

        eff_to = cs_model.effective_to or date.max
        code_obj = Code(
            code_set_id=cs_model.code_set_id,
            system=canonical_system,
            version=cs_model.version,
            effective_from=cs_model.effective_from,
            effective_to=eff_to,
            code=code_model.code,
            description=code_model.description,
            billable=bool(code_model.billable),
        )

        try:
            code_obj.validate_on(dos)
        except InvalidCodeDateError as exc:
            return {
                "valid": False,
                "billable": code_obj.is_billable(),
                "code": raw_code,
                "normalized_code": code_obj.code,
                "system": canonical_system,
                "type": short_type,
                "dos": dos.isoformat(),
                "code_set_id": cs_model.code_set_id,
                "version": cs_model.version,
                "description": code_obj.description,
                "effective_from": cs_model.effective_from.isoformat(),
                "effective_to": cs_model.effective_to.isoformat() if cs_model.effective_to else None,
                "reason": str(exc),
            }

        is_billable = code_obj.is_billable()
        if require_billable and not is_billable:
            return {
                "valid": False,
                "billable": False,
                "code": raw_code,
                "normalized_code": code_obj.code,
                "system": canonical_system,
                "type": short_type,
                "dos": dos.isoformat(),
                "code_set_id": cs_model.code_set_id,
                "version": cs_model.version,
                "description": code_obj.description,
                "effective_from": cs_model.effective_from.isoformat(),
                "effective_to": cs_model.effective_to.isoformat() if cs_model.effective_to else None,
                "reason": f"Code '{code_obj.code}' is non-billable in {cs_model.code_set_id}.",
            }

        return {
            "valid": True,
            "billable": is_billable,
            "code": raw_code,
            "normalized_code": code_obj.code,
            "system": canonical_system,
            "type": short_type,
            "dos": dos.isoformat(),
            "code_set_id": cs_model.code_set_id,
            "version": cs_model.version,
            "description": code_obj.description,
            "effective_from": cs_model.effective_from.isoformat(),
            "effective_to": cs_model.effective_to.isoformat() if cs_model.effective_to else None,
            "reason": None,
        }

    checked_sets = ", ".join(cs.code_set_id for cs in active_sets)
    return {
        "valid": False,
        "billable": False,
        "code": raw_code,
        "normalized_code": normalized,
        "system": canonical_system,
        "type": short_type,
        "dos": dos.isoformat(),
        "code_set_id": active_sets[0].code_set_id,
        "version": active_sets[0].version,
        "description": None,
        "effective_from": active_sets[0].effective_from.isoformat(),
        "effective_to": active_sets[0].effective_to.isoformat() if active_sets[0].effective_to else None,
        "reason": f"Code '{raw_code}' is not valid in active {canonical_system} code set(s) ({checked_sets}) for DOS {dos.isoformat()}.",
    }


def find_related_code_for_query(code_set: CodeSet, code: str) -> str:
    """Find an alternative code in the same category for low-confidence clinician queries."""
    related = code_set.get_related_codes(code)
    for item in related:
        if item.is_billable():
            return item.code
    if related:
        return related[0].code
    return f"{normalize_code(code)}-ALT"
