from datetime import date

import pytest

from coding.reference.drg_rule_loader import (
    load_drg_rules,
    DRGRuleValidationError,
)

from coding.grouping.rules import get_drg_rule_set_id


HEADER = (
    "drg_code_set_id,diagnosis_code,"
    "procedure_code,drg_code\n"
)

VALID_ROW = "drg_fy2025_apr,I2102,027034Z,322\n"


def create_csv(tmp_path, content):

    path = tmp_path / "drg_cases.csv"

    path.write_text(content, encoding="utf-8")

    return path


def test_valid_dataset(tmp_path):

    path = create_csv(
        tmp_path, HEADER + VALID_ROW
    )

    result = load_drg_rules(path)

    assert result == {
        "drg_fy2025_apr": {
            ("I2102", "027034Z"): "322"
        }
    }


def test_leading_zero_preserved(tmp_path):

    path = create_csv(
        tmp_path,
        HEADER + "drg_fy2025_apr,G911,00160J6,033\n"
    )

    result = load_drg_rules(path)

    assert result["drg_fy2025_apr"][
        ("G911", "00160J6")
    ] == "033"


def test_missing_file(tmp_path):

    with pytest.raises(
        DRGRuleValidationError,
        match="not found"
    ):

        load_drg_rules(tmp_path / "missing.csv")


def test_empty_dataset(tmp_path):

    path = create_csv(tmp_path, HEADER)

    with pytest.raises(
        DRGRuleValidationError,
        match="empty"
    ):

        load_drg_rules(path)


def test_invalid_columns(tmp_path):

    path = create_csv(
        tmp_path, "diagnosis,procedure,drg\n"
    )

    with pytest.raises(
        DRGRuleValidationError,
        match="columns"
    ):

        load_drg_rules(path)


@pytest.mark.parametrize(
    "row",
    [
        "drg_fy2025_apr,I2102,027034Z\n",
        "drg_fy2025_apr,I2102,027034Z,322,extra\n",
    ]
)
def test_malformed_rows(tmp_path, row):

    path = create_csv(tmp_path, HEADER + row)

    with pytest.raises(
        DRGRuleValidationError,
        match="Malformed"
    ):

        load_drg_rules(path)


@pytest.mark.parametrize(
    "row",
    [
        "invalid,I2102,027034Z,322\n",
        "drg_fy2025_jan,I2102,027034Z,322\n",
        "drg_fy2025_apr,INVALID,027034Z,322\n",
        "drg_fy2025_apr,,027034Z,322\n",
        "drg_fy2025_apr,I2102,INVALID,322\n",
        "drg_fy2025_apr,I2102,,322\n",
        "drg_fy2025_apr,I2102,027034Z,ABC\n",
        "drg_fy2025_apr,I2102,027034Z,33\n",
        "drg_fy2025_apr,I2102,027034Z,1234\n",
    ]
)
def test_invalid_values(tmp_path, row):

    path = create_csv(tmp_path, HEADER + row)

    with pytest.raises(DRGRuleValidationError):

        load_drg_rules(path)


def test_duplicate_rule(tmp_path):

    path = create_csv(
        tmp_path,
        HEADER + VALID_ROW + VALID_ROW
    )

    with pytest.raises(
        DRGRuleValidationError,
        match="Duplicate"
    ):

        load_drg_rules(path)


def test_conflicting_rule(tmp_path):

    path = create_csv(
        tmp_path,
        HEADER + VALID_ROW
        + "drg_fy2025_apr,I2102,027034Z,323\n"
    )

    with pytest.raises(
        DRGRuleValidationError,
        match="Conflicting"
    ):

        load_drg_rules(path)


def test_multiple_versions(tmp_path):

    path = create_csv(
        tmp_path,
        HEADER + VALID_ROW
        + "drg_fy2026_oct,I2102,027034Z,323\n"
    )

    result = load_drg_rules(path)

    assert len(result) == 2

    assert result["drg_fy2025_apr"][
        ("I2102", "027034Z")
    ] == "322"

    assert result["drg_fy2026_oct"][
        ("I2102", "027034Z")
    ] == "323"


def test_code_normalization(tmp_path):

    path = create_csv(
        tmp_path,
        HEADER
        + "drg_fy2025_apr, i21.02 ,027034z,322\n"
    )

    result = load_drg_rules(path)

    assert result["drg_fy2025_apr"][
        ("I2102", "027034Z")
    ] == "322"


@pytest.mark.parametrize(
    "discharge_date, expected",
    [
        (date(2025, 3, 31), "drg_fy2025_oct"),
        (date(2025, 4, 1), "drg_fy2025_apr"),
        (date(2025, 9, 30), "drg_fy2025_apr"),
        (date(2025, 10, 1), "drg_fy2026_oct"),
        (date(2026, 1, 1), "drg_fy2026_oct"),
        (date(2026, 3, 31), "drg_fy2026_oct"),
        (date(2026, 4, 1), "drg_fy2026_apr"),
        (date(2026, 10, 1), "drg_fy2027_oct"),
    ]
)
def test_reference_period_selection(
    discharge_date, expected
):

    assert get_drg_rule_set_id(
        discharge_date
    ) == expected


@pytest.mark.parametrize(
    "invalid_date",
    [None, "2025-05-15"]
)
def test_invalid_date(invalid_date):

    with pytest.raises(ValueError):

        get_drg_rule_set_id(invalid_date)
