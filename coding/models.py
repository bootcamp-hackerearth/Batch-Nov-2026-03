"""Domain dataclasses for all 8 TDD Section 13 entities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional
import uuid

from coding.finalise.checks import FinalCode
from coding.grouping.drg import DRGResult
from coding.reference.load_code_sets import Code, CodeSet
from coding.routing.queries import Query

VALID_SETTINGS = frozenset({"inpatient", "outpatient"})
VALID_ENCOUNTER_STATUSES = frozenset(
    {"open", "suggested", "queried", "coded", "final", "grouped"}
)
VALID_AUTHOR_ROLES = frozenset({"physician", "nurse", "other"})
VALID_SUGGESTION_TYPES = frozenset({"dx", "px"})
VALID_SUGGESTION_STATUSES = frozenset({"pending", "accepted", "rejected", "queried"})

__all__ = [
    "Code",
    "CodeSet",
    "DRGResult",
    "Encounter",
    "FinalCode",
    "Note",
    "Query",
    "Suggestion",
]


def _validate_uuid(value: str, field_name: str) -> None:
    """Validate that value is a canonical UUID string."""
    try:
        uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(f"{field_name} must be a valid UUID, got {value!r}") from exc


@dataclass
class Encounter:
    """Inpatient or outpatient clinical encounter matching TDD Section 13."""

    enc_id: str
    patient_ref: str
    setting: str
    admit_date: Optional[date]
    discharge_date: Optional[date]
    dos: date
    payer: str
    status: str = "open"

    def __post_init__(self) -> None:
        _validate_uuid(self.enc_id, "enc_id")
        if not self.patient_ref or not self.patient_ref.strip():
            raise ValueError("patient_ref is required")
        if self.setting not in VALID_SETTINGS:
            raise ValueError(f"Invalid setting: {self.setting!r}")
        if not self.payer or not self.payer.strip():
            raise ValueError("payer is required")
        if self.status not in VALID_ENCOUNTER_STATUSES:
            raise ValueError(f"Invalid encounter status: {self.status!r}")


@dataclass
class Note:
    """Clinical note text matching TDD Section 13."""

    note_id: str
    enc_id: str
    author_role: str
    text: str
    signed_at: datetime

    def __post_init__(self) -> None:
        _validate_uuid(self.note_id, "note_id")
        _validate_uuid(self.enc_id, "enc_id")
        if self.author_role not in VALID_AUTHOR_ROLES:
            raise ValueError(f"Invalid author_role: {self.author_role!r}")
        if not self.text or not self.text.strip():
            raise ValueError("text is required")


@dataclass
class Suggestion:
    """Candidate medical code suggestion matching TDD Section 13."""

    sugg_id: str
    enc_id: str
    code: str
    code_set_id: str
    type: str
    confidence: float
    evidence_note_id: str
    evidence_sentence_no: int
    evidence_text: str
    status: str = "pending"

    def __post_init__(self) -> None:
        _validate_uuid(self.sugg_id, "sugg_id")
        _validate_uuid(self.enc_id, "enc_id")
        _validate_uuid(self.evidence_note_id, "evidence_note_id")
        if not self.code or not self.code.strip():
            raise ValueError("code is required")
        if not self.code_set_id or not self.code_set_id.strip():
            raise ValueError("code_set_id is required")
        if self.type not in VALID_SUGGESTION_TYPES:
            raise ValueError(f"Invalid suggestion type: {self.type!r}")
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise ValueError(f"confidence must be in [0, 1], got {self.confidence!r}")
        if self.evidence_sentence_no < 1:
            raise ValueError("evidence_sentence_no must be >= 1")
        if not self.evidence_text or not self.evidence_text.strip():
            raise ValueError("evidence_text is required (R-07)")
        if self.status not in VALID_SUGGESTION_STATUSES:
            raise ValueError(f"Invalid suggestion status: {self.status!r}")
