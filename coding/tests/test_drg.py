from datetime import date

from coding.reference.drg_table import get_fiscal_year


def test_fiscal_year_before_october():
    assert get_fiscal_year(date(2026, 9, 30)) == 2026


def test_fiscal_year_start():
    assert get_fiscal_year(date(2026, 10, 1)) == 2027


def test_fiscal_year_december():
    assert get_fiscal_year(date(2026, 12, 2)) == 2027


def test_fiscal_year_january():
    assert get_fiscal_year(date(2027, 1, 1)) == 2027