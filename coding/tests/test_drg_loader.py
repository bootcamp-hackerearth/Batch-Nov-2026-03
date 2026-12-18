
from datetime import date

import pytest

from coding.reference.drg_loader import (
    DRGSet,
    InvalidForDOS,
    load_drg,
)


HEADER = (
    "MS-DRG\tMDC\tTYPE\tMS-DRG Title\t"
    "Weights - 10% Cap Applied\n"
)

VALID_ROW = "001\tPRE\tSURG\tHeart transplant\t28.1683\n"


@pytest.fixture
def drg_set():
    return DRGSet(
        drg_code_set_id="drg_test",
        version="FY2025_APR",
        effective_from=date(2025, 4, 1),
        effective_to=date(2025, 9, 30),
    )


def create_file(tmp_path, content, encoding="utf-8"):
    path = tmp_path / "test_drg.txt"
    path.write_text(content, encoding=encoding)
    return path


def test_valid_reference_file(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\n" + HEADER + VALID_ROW,
    )

    result = drg_set.parse_txt(path)

    assert len(result) == 1
    assert result["001"].Weight == pytest.approx(28.1683)


def test_windows_encoding(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5 — FY 2025\n" + HEADER + VALID_ROW,
        encoding="cp1252",
    )

    drg_set.parse_txt(path)

    assert drg_set.get_code("001") is not None


def test_multiline_header(tmp_path, drg_set):
    header = (
        'MS-DRG\tMDC\tTYPE\tMS-DRG Title\t'
        '"Weights - 10% \nCap Applied"\n'
    )

    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\n" + header + VALID_ROW,
    )

    drg_set.parse_txt(path)

    assert drg_set.get_code("001").Weight == pytest.approx(28.1683)


def test_fiscal_year_mismatch(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2026\n" + HEADER + VALID_ROW,
    )

    with pytest.raises(ValueError, match="version mismatch"):
        drg_set.parse_txt(path)


def test_missing_fiscal_year(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5\n" + HEADER + VALID_ROW,
    )

    with pytest.raises(ValueError, match="Fiscal year missing"):
        drg_set.parse_txt(path)


def test_missing_header(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\nInvalid data\n",
    )

    with pytest.raises(ValueError, match="Could not find"):
        drg_set.parse_txt(path)


def test_missing_required_column(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\nMS-DRG\tMDC\tTYPE\n",
    )

    with pytest.raises(ValueError, match="Missing required columns"):
        drg_set.parse_txt(path)


def test_duplicate_drg_code(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\n" + HEADER + VALID_ROW + VALID_ROW,
    )

    with pytest.raises(ValueError, match="Duplicate DRG code"):
        drg_set.parse_txt(path)

    assert len(drg_set._codes) == 0


@pytest.mark.parametrize("weight", ["-1.5", "nan", "inf", "-inf"])
def test_invalid_relative_weight(tmp_path, drg_set, weight):
    row = f"001\tPRE\tSURG\tHeart transplant\t{weight}\n"

    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\n" + HEADER + row,
    )

    with pytest.raises(ValueError, match="Invalid relative weight"):
        drg_set.parse_txt(path)


@pytest.mark.parametrize("weight", ["", "."])
def test_missing_relative_weight(tmp_path, drg_set, weight):
    row = f"001\tPRE\tSURG\tHeart transplant\t{weight}\n"

    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\n" + HEADER + row,
    )

    drg_set.parse_txt(path)

    assert drg_set.get_code("001").Weight is None


def test_invalid_column_count(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\n" + HEADER + "001\tPRE\n",
    )

    with pytest.raises(ValueError, match="Invalid column count"):
        drg_set.parse_txt(path)


def test_empty_reference_file(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\n" + HEADER,
    )

    with pytest.raises(ValueError, match="No DRG codes"):
        drg_set.parse_txt(path)


def test_missing_description(tmp_path, drg_set):
    path = create_file(
        tmp_path,
        "TABLE 5 - FY 2025\n" + HEADER
        + "001\tPRE\tSURG\t\t28.1683\n",
    )

    with pytest.raises(ValueError, match="Missing description"):
        drg_set.parse_txt(path)


def test_effective_date_boundaries(drg_set):
    assert drg_set.is_valid_on(date(2025, 4, 1))
    assert drg_set.is_valid_on(date(2025, 9, 30))
    assert not drg_set.is_valid_on(date(2025, 3, 31))
    assert not drg_set.is_valid_on(date(2025, 10, 1))


def test_invalid_date_lookup(drg_set):
    with pytest.raises(InvalidForDOS):
        drg_set.get_code_for_dos(
            "001",
            date(2025, 10, 1),
        )


def test_code_normalization(drg_set):
    drg_set.add_code(
        "001",
        "Heart transplant",
        "PRE",
        "SURG",
        28.1683,
    )

    assert drg_set.get_code("1").code == "001"
    assert drg_set.get_code(" 001 ").code == "001"


def test_unknown_drg_code(drg_set):
    assert drg_set.get_code("999") is None


def test_october_fiscal_year_boundary():
    start, end = DRGSet.date_bounds(2026, "oct")

    assert start == date(2025, 10, 1)
    assert end == date(2026, 3, 31)


def test_invalid_period():
    with pytest.raises(ValueError):
        DRGSet.date_bounds(2025, "jan")


def test_missing_reference_directory(tmp_path):
    assert load_drg(tmp_path) == {}


def test_unverified_folder_is_skipped(tmp_path):
    folder = tmp_path / "ms-drg" / "pending_verification"
    folder.mkdir(parents=True)

    (folder / "unverified.txt").write_text(
        "Unverified reference data",
        encoding="utf-8",
    )

    assert load_drg(tmp_path) == {}
