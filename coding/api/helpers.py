"""Shared request parsing and reference-data helpers for API blueprints."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from flask import request

from coding.api.errors import APIError
from coding.reference.drg_loader import DRGSet, load_drg
from coding.reference.load_code_sets import CodeSet as RefCodeSet, load_icd10

_ICD10_CACHE: dict[str, RefCodeSet] | None = None
_DRG_CACHE: dict[str, DRGSet] | None = None


def get_icd10_sets() -> dict[str, RefCodeSet]:
    global _ICD10_CACHE
    if _ICD10_CACHE is None:
        _ICD10_CACHE = load_icd10(Path("data"))
    return _ICD10_CACHE


def get_drg_sets() -> dict[str, DRGSet]:
    global _DRG_CACHE
    if _DRG_CACHE is None:
        _DRG_CACHE = load_drg(Path("data"))
    return _DRG_CACHE


def require_json() -> dict[str, Any]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise APIError("Request body must be valid JSON.", 400)
    return data


def parse_date(value: Any, field: str) -> date:
    if not isinstance(value, str) or not value.strip():
        raise APIError(f"Field '{field}' must be an ISO date string (YYYY-MM-DD).", 400)
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise APIError(f"Invalid date format for '{field}': {value}", 400) from exc


def parse_datetime(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        return datetime.now(timezone.utc).replace(tzinfo=None)
    cleaned = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(cleaned).replace(tzinfo=None)
    except ValueError:
        return datetime.now(timezone.utc).replace(tzinfo=None)
