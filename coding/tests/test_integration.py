"""End-to-end integration tests for the medical coding CLI pipeline in main.py."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from coding.finalise.checks import FinalisationError  # noqa: E402
from coding.routing.queries import Query  # noqa: E402
from main import (  # noqa: E402
    build_hardcoded_encounters,
    run_pipeline,
    validate_finalisation_rules,
)

DATA_DIR = REPO_ROOT / "data"


def test_build_hardcoded_encounters_and_open_query_validation():
    """Verify hardcoded encounter fixtures and direct open-query finalisation blocking."""
    encounters = build_hardcoded_encounters()
    assert len(encounters) == 5
    assert sum(1 for enc in encounters if enc.setting == "inpatient") == 4
    assert sum(1 for enc in encounters if enc.setting == "outpatient") == 1
    assert all(enc.notes for enc in encounters)

    sample_enc = encounters[0]
    sample_enc.queries.append(
        Query(
            enc_id=sample_enc.enc_id,
            question="Confirm principal diagnosis specificity.",
            options=["I2102", "I2109"],
        )
    )
    with pytest.raises(ValueError, match="open query"):
        validate_finalisation_rules(sample_enc, {})


def test_end_to_end_pipeline_success(capsys):
    """Verify full pipeline completes across all 5 encounters, DRG grouping, escalation, and audit."""
    run_pipeline(DATA_DIR)
    output = capsys.readouterr().out

    for patient_num in range(1001, 1006):
        assert f"Patient/PAT-2025-{patient_num}" in output

    assert output.count("All finalisation rules passed -> encounter status=final") == 5
    assert "Grouped DRG: 399 (FY2025-APR)" in output
    assert "Grouped DRG: 470 (FY2025-APR)" in output
    assert (
        "MS-DRG Grouping skipped/rejected: MS-DRG grouping is applicable only to inpatient encounters."
        in output
    )
    assert "Spec Reference (applicable=False): MS-DRG 206" in output
    assert "-> status=queried" in output
    assert "-> query status=closed" in output
    assert "Overdue query escalated=True, status=escalated" in output
    assert (
        "b7e49d20-8c31-4a6f-9e2b-203948576102: initial_weight=1.1447 -> "
        "final_weight=1.1447 | eligible=False"
    ) in output
    assert (
        "c9d12a54-3f78-4c92-b5a1-304958671203: initial_weight=1.1447 -> "
        "final_weight=1.9289 | eligible=True"
    ) in output
    assert "Inpatient cohort eligible for upcoding audit: 1/2" in output


def test_single_encounter_filter_and_invalid_filter(capsys):
    """Verify encounter_filter isolates one encounter and rejects unknown filters."""
    run_pipeline(DATA_DIR, encounter_filter="Patient/PAT-2025-1002")
    output = capsys.readouterr().out

    assert "Encounter 1: Patient/PAT-2025-1002" in output
    assert "All finalisation rules passed -> encounter status=final" in output
    assert "Grouped DRG: 399 (FY2025-APR)" in output
    for other_patient in ("1001", "1003", "1004", "1005"):
        assert f"Patient/PAT-2025-{other_patient}" not in output

    with pytest.raises(ValueError, match="Unknown encounter ID / patient_ref"):
        run_pipeline(DATA_DIR, encounter_filter="Patient/PAT-9999-UNKNOWN")


def test_end_to_end_blocked_by_unclosed_query(monkeypatch):
    """Verify pipeline finalisation fails when a clinician query stays answered/unclosed."""
    monkeypatch.setattr(Query, "close", lambda self: None)

    with pytest.raises(FinalisationError, match="unresolved query"):
        run_pipeline(DATA_DIR, encounter_filter="Patient/PAT-2025-1003")


def test_end_to_end_blocked_by_open_query(monkeypatch):
    """Verify pipeline finalisation fails when a clinician query remains open."""
    monkeypatch.setattr(Query, "answer", lambda self, response: None)
    monkeypatch.setattr(Query, "close", lambda self: None)

    with pytest.raises(ValueError, match="open query"):
        run_pipeline(DATA_DIR, encounter_filter="Patient/PAT-2025-1003")


def test_interactive_query_prompt_with_mocked_stdin(monkeypatch, capsys):
    """Verify interactive=True prompts via stdin, retries invalid input, and closes query."""
    monkeypatch.setattr(sys, "stdin", io.StringIO("invalid\n2\n"))

    run_pipeline(
        DATA_DIR,
        encounter_filter="Patient/PAT-2025-1003",
        interactive=True,
    )
    output = capsys.readouterr().out

    assert (
        "[Interactive Query] c9d12a54-3f78-4c92-b5a1-304958671203 "
        "(Patient/PAT-2025-1003)"
    ) in output
    assert "Invalid choice, please enter a valid option number." in output
    assert "Clinician answered 'M19011' -> query status=closed" in output
    assert "All finalisation rules passed -> encounter status=final" in output
    assert "Grouped DRG: 470 (FY2025-APR)" in output
