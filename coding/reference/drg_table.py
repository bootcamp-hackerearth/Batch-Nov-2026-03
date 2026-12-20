from datetime import date


def get_fiscal_year(discharge_date: date) -> int:
    """Return the fiscal year based on the discharge date."""

    if discharge_date.month >= 10:
        return discharge_date.year + 1

    return discharge_date.year
