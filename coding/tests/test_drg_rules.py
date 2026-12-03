from datetime import date

import pytest

from coding.grouping.rules import lookup_drg


@pytest.mark.parametrize(
    "diagnosis, procedure, discharge_date, expected_drg",
    [
        ("I2102", "027034Z", date(2025, 5, 15), "322"),
        ("K3530", "0DTJ4ZZ", date(2025, 6, 5), "399"),
        ("M1711", "0SRC0J9", date(2025, 7, 11), "470"),
        ("G911", "00160J6", date(2025, 8, 21), "033"),
    ],
)
def test_drg_mappings(
    diagnosis, procedure, discharge_date, expected_drg
):
    assert lookup_drg(
        diagnosis, procedure, discharge_date
    ) == expected_drg


def test_code_normalization():
    assert lookup_drg(
        " i21.02 ", "027034z", date(2025, 5, 15)
    ) == "322"


def test_unsupported_code_combination():
    with pytest.raises(
        ValueError, match="No matching DRG grouping rule found"
    ):
        lookup_drg(
            "J189", "027034Z", date(2025, 5, 15)
        )


@pytest.mark.parametrize(
    "discharge_date",
    [
        date(2025, 3, 31),
        date(2025, 10, 1),
    ],
)
def test_unsupported_discharge_date(discharge_date):
    with pytest.raises(
        ValueError, match="DRG grouping rules are unavailable"
    ):
        lookup_drg("I2102", "027034Z", discharge_date)


@pytest.mark.parametrize(
    "discharge_date",
    [
        date(2025, 4, 1),
        date(2025, 9, 30),
    ],
)
def test_valid_reference_period_boundaries(discharge_date):
    assert lookup_drg(
        "I2102", "027034Z", discharge_date
    ) == "322"
from coding.grouping.drg import (
    group_encounter,
    DRGGroupingError,
)


@pytest.mark.parametrize(
    "diagnosis, procedure, expected_drg",
    [
        ("I2102", "027034Z", "322"),
        ("K3530", "0DTJ4ZZ", "399"),
        ("M1711", "0SRC0J9", "470"),
        ("G911", "00160J6", "033"),
    ],
)
def test_integrated_drg_grouping(
    diagnosis, procedure, expected_drg
):
    result = group_encounter(
        "ENC001",
        "final",
        date(2025, 5, 15),
        patient_type="inpatient",
        diagnosis_code=diagnosis,
        procedure_code=procedure,
    )

    assert result.enc_id == "ENC001"
    assert result.drg_code == expected_drg
    assert result.drg_version == "FY2025-APR"
    assert result.grouped_at is not None


def test_integrated_unsupported_codes():
    with pytest.raises(
        DRGGroupingError,
        match="No matching DRG grouping rule found",
    ):
        group_encounter(
            "ENC002",
            "final",
            date(2025, 5, 15),
            patient_type="inpatient",
            diagnosis_code="J189",
            procedure_code="027034Z",
        )