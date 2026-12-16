import pytest

from datetime import date, datetime, timezone

from coding.reference.drg_table import get_fiscal_year

from coding.grouping.drg import (
    DRGResult,
    DRGGroupingError,
    validate_encounter_status,
    validate_patient_type,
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
            date(2026, 12, 2),
            patient_type="inpatient"
        )


def test_grouping_requires_fy2027_logic():
    with pytest.raises(
        DRGGroupingError,
        match="FY2027"
    ):
        group_encounter(
            "ENC001",
            "final",
            date(2026, 12, 2),
            patient_type="inpatient"
        )


def test_grouping_requires_fy2026_logic():
    with pytest.raises(
        DRGGroupingError,
        match="FY2026"
    ):
        group_encounter(
            "ENC002",
            "final",
            date(2026, 9, 30),
            patient_type="inpatient"
        )
# Patient type validation tests

def test_inpatient_encounter():
    assert validate_patient_type("inpatient") is None


def test_outpatient_encounter():
    with pytest.raises(
        DRGGroupingError,
        match="only to inpatient encounters"
    ):
        validate_patient_type("outpatient")


def test_invalid_patient_type():
    with pytest.raises(DRGGroupingError):
        validate_patient_type("unknown")

def test_grouping_rejects_outpatient():
    with pytest.raises(
        DRGGroupingError,
        match="only to inpatient encounters"
    ):
        group_encounter(
            "ENC003",
            "final",
            date(2026, 12, 2),
            patient_type="outpatient"
        )
def test_successful_grouping():
    def mock_grouper(enc_id, discharge_date):
        return "193"

    result = group_encounter(
        "ENC001",
        "final",
        date(2026, 12, 2),
        patient_type="inpatient",
        grouper=mock_grouper
    )

    assert result.enc_id == "ENC001"
    assert result.drg_code == "193"
    assert result.drg_version == "FY2027"
    assert result.grouped_at.tzinfo == timezone.utc


def test_grouping_empty_drg_code():
    with pytest.raises(
        DRGGroupingError,
        match="No valid DRG code"
    ):
        group_encounter(
            "ENC001",
            "final",
            date(2026, 12, 2),
            patient_type="inpatient",
            grouper=lambda enc_id, discharge_date: ""
        )


def test_grouping_blank_drg_code():
    with pytest.raises(
        DRGGroupingError,
        match="No valid DRG code"
    ):
        group_encounter(
            "ENC001",
            "final",
            date(2026, 12, 2),
            patient_type="inpatient",
            grouper=lambda enc_id, discharge_date: "   "
        )

from coding.grouping.drg import calculate_initial_drg


def test_initial_drg_valid_encounter():
    result = calculate_initial_drg(
        date(2025, 5, 15),
        "inpatient",
        "I2102",
        "027034Z"
    )

    assert result == "322"


def test_initial_drg_outpatient():
    with pytest.raises(DRGGroupingError, match="only to inpatient"):
        calculate_initial_drg(
            date(2025, 5, 15),
            "outpatient",
            "I2102",
            "027034Z"
        )


def test_initial_drg_unsupported_date():
    with pytest.raises(DRGGroupingError, match="no supported DRG version"):
        calculate_initial_drg(
            date(2028, 10, 15),
            "inpatient",
            "I2102",
            "027034Z"
        )


def test_initial_drg_missing_code():
    with pytest.raises(DRGGroupingError, match="codes are required"):
        calculate_initial_drg(
            date(2025, 5, 15),
            "inpatient",
            "",
            "027034Z"
        )


def test_initial_drg_unknown_combination():
    with pytest.raises(DRGGroupingError, match="mz-drg rejected"):
        calculate_initial_drg(
            date(2025, 5, 15),
            "inpatient",
            "INVALID",
            "027034Z"
        )
