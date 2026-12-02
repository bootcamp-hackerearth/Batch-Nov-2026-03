import pytest

from datetime import date, datetime, timezone

from coding.reference.drg_table import get_fiscal_year

from coding.grouping.drg import (
    DRGResult,
    DRGGroupingError,
    validate_encounter_status,
    create_drg_result,
    group_encounter
)


# Fiscal year tests

def test_fiscal_year_before_october():
    assert get_fiscal_year(date(2026, 9, 30)) == 2026


def test_fiscal_year_start():
    assert get_fiscal_year(date(2026, 10, 1)) == 2027


def test_fiscal_year_december():
    assert get_fiscal_year(date(2026, 12, 2)) == 2027


def test_fiscal_year_january():
    assert get_fiscal_year(date(2027, 1, 1)) == 2027


# DRG result tests

def test_drg_result_creation():
    timestamp = datetime.now(timezone.utc)

    result = DRGResult(
        "ENC001",
        "193",
        "FY2027",
        timestamp
    )

    assert result.enc_id == "ENC001"
    assert result.drg_code == "193"
    assert result.drg_version == "FY2027"
    assert result.grouped_at == timestamp


def test_automatic_grouping_timestamp():
    before = datetime.now(timezone.utc)

    result = create_drg_result(
        "ENC001", "193", "FY2027"
    )

    after = datetime.now(timezone.utc)

    assert result.grouped_at.tzinfo == timezone.utc
    assert before <= result.grouped_at <= after


# Encounter status tests

def test_finalised_encounter():
    assert validate_encounter_status("final") is None


def test_unfinished_encounter():
    with pytest.raises(DRGGroupingError):
        validate_encounter_status("pending")


# DRG grouping structure tests

def test_grouping_rejects_pending_encounter():
    with pytest.raises(
        DRGGroupingError,
        match="Encounter must be finalised"
    ):
        group_encounter(
            "ENC001",
            "pending",
            date(2026, 12, 2)
        )


def test_grouping_requires_fy2027_logic():
    with pytest.raises(
        DRGGroupingError,
        match="FY2027"
    ):
        group_encounter(
            "ENC001",
            "final",
            date(2026, 12, 2)
        )


def test_grouping_requires_fy2026_logic():
    with pytest.raises(
        DRGGroupingError,
        match="FY2026"
    ):
        group_encounter(
            "ENC002",
            "final",
            date(2026, 9, 30)
        )