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
from types import SimpleNamespace
from coding.grouping.drg import (
    extract_grouping_codes,
    group_final_codes,
)


def make_final_codes():
    return [
        SimpleNamespace(
            encounter_id="ENC001",
            code="I2102",
            code_type="ICD-10-CM",
            seq=1
        ),
        SimpleNamespace(
            encounter_id="ENC001",
            code="027034Z",
            code_type="ICD-10-PCS",
            seq=2
        ),
    ]


def test_extract_grouping_codes():
    assert extract_grouping_codes(
        "ENC001", make_final_codes()
    ) == ("I2102", "027034Z")


def test_group_final_codes():
    result = group_final_codes(
        "ENC001",
        "final",
        date(2025, 5, 15),
        "inpatient",
        make_final_codes()
    )

    assert result.drg_code == "322"
    assert result.drg_version == "FY2025-APR"


def test_missing_principal_diagnosis():
    codes = make_final_codes()[1:]

    with pytest.raises(DRGGroupingError):
        extract_grouping_codes("ENC001", codes)


def test_missing_procedure():
    codes = make_final_codes()[:1]

    with pytest.raises(DRGGroupingError):
        extract_grouping_codes("ENC001", codes)


def test_multiple_procedures():
    codes = make_final_codes()
    codes.append(
        SimpleNamespace(
            encounter_id="ENC001",
            code="0DTJ4ZZ",
            code_type="ICD-10-PCS",
            seq=3
        )
    )

    with pytest.raises(DRGGroupingError):
        extract_grouping_codes("ENC001", codes)


def test_different_encounter():
    with pytest.raises(DRGGroupingError):
        extract_grouping_codes(
            "ENC002", make_final_codes()
        )

def test_t05_20_known_drg_cases():
    import csv
    from pathlib import Path
    from datetime import date
    from coding.grouping.rules import lookup_drg
    with Path("data/drg_cases.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 20
    for row in rows:
        assert lookup_drg(row["principal_dx"], row["procedure"], date.fromisoformat(row["discharge_date"])) == row["expected_drg"]
