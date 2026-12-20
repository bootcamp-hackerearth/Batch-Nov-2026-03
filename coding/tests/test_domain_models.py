"""Unit tests for the 8-entity domain models in coding.models."""

from __future__ import annotations

from datetime import date, datetime, timezone
import uuid

import pytest

from coding.models import (
    Code,
    CodeSet,
    DRGResult,
    Encounter,
    FinalCode,
    Note,
    Query,
    Suggestion,
)


def test_domain_model_exports_all_eight_entities() -> None:
    """Verify all 8 TDD Section 13 domain classes are importable from coding.models."""
    assert all(
        cls is not None
        for cls in (
            CodeSet,
            Code,
            Encounter,
            Note,
            Suggestion,
            Query,
            FinalCode,
            DRGResult,
        )
    )


def test_valid_encounter_note_and_suggestion() -> None:
    """Verify valid Encounter, Note, and Suggestion construction."""
    enc_id = str(uuid.uuid4())
    note_id = str(uuid.uuid4())
    sugg_id = str(uuid.uuid4())

    enc = Encounter(
        enc_id=enc_id,
        patient_ref="Patient/PAT-2025-1001",
        setting="inpatient",
        admit_date=date(2025, 5, 12),
        discharge_date=date(2025, 5, 15),
        dos=date(2025, 5, 12),
        payer="Medicare Part A",
    )
    note = Note(
        note_id=note_id,
        enc_id=enc_id,
        author_role="physician",
        text="Patient diagnosed with pneumonia.",
        signed_at=datetime.now(timezone.utc),
    )
    sugg = Suggestion(
        sugg_id=sugg_id,
        enc_id=enc_id,
        code="J189",
        code_set_id="icd10cm_fy2025_apr",
        type="dx",
        confidence=0.92,
        evidence_note_id=note_id,
        evidence_sentence_no=1,
        evidence_text="Patient diagnosed with pneumonia.",
    )
    assert enc.status == "open"
    assert note.author_role == "physician"
    assert sugg.status == "pending"


def test_invalid_domain_model_values_raise() -> None:
    """Verify validation rejects bad UUIDs, enums, confidence, and evidence."""
    enc_id = str(uuid.uuid4())
    note_id = str(uuid.uuid4())

    with pytest.raises(ValueError, match="enc_id"):
        Encounter(
            enc_id="not-a-uuid",
            patient_ref="Patient/1",
            setting="inpatient",
            admit_date=None,
            discharge_date=date(2025, 5, 15),
            dos=date(2025, 5, 12),
            payer="Medicare",
        )

    with pytest.raises(ValueError, match="setting"):
        Encounter(
            enc_id=enc_id,
            patient_ref="Patient/1",
            setting="emergency",
            admit_date=None,
            discharge_date=None,
            dos=date(2025, 5, 12),
            payer="Medicare",
        )

    with pytest.raises(ValueError, match="author_role"):
        Note(
            note_id=note_id,
            enc_id=enc_id,
            author_role="billing",
            text="Valid text",
            signed_at=datetime.now(timezone.utc),
        )

    with pytest.raises(ValueError, match="confidence"):
        Suggestion(
            sugg_id=str(uuid.uuid4()),
            enc_id=enc_id,
            code="J189",
            code_set_id="icd10cm_fy2025_apr",
            type="dx",
            confidence=1.25,
            evidence_note_id=note_id,
            evidence_sentence_no=1,
            evidence_text="Pneumonia.",
        )

    with pytest.raises(ValueError, match="evidence_text"):
        Suggestion(
            sugg_id=str(uuid.uuid4()),
            enc_id=enc_id,
            code="J189",
            code_set_id="icd10cm_fy2025_apr",
            type="dx",
            confidence=0.90,
            evidence_note_id=note_id,
            evidence_sentence_no=1,
            evidence_text="   ",
        )
