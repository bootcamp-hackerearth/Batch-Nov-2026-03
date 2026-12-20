from datetime import date

from coding.reference.drg_table import get_fiscal_year

# Provisional Sprint 1 demonstration rules.
DRG_RULES_FY2025_APR = {
    ("I2102", "027034Z"): "322",
    ("K3530", "0DTJ4ZZ"): "399",
    ("M1711", "0SRC0J9"): "470",
    ("G911", "00160J6"): "033",
}


def normalize_code(code: str) -> str:
    return code.strip().replace(".", "").upper()


# Register each verified rule set under its own effective release.
RULES_BY_VERSION = {"FY2025-APR": DRG_RULES_FY2025_APR}


def release_for(discharge_date: date) -> str:
    period = "APR" if 4 <= discharge_date.month <= 9 else "OCT"
    return f"FY{get_fiscal_year(discharge_date)}-{period}"


def lookup_drg(
    diagnosis_code: str,
    procedure_code: str,
    discharge_date: date,
) -> str:

    rules = RULES_BY_VERSION.get(release_for(discharge_date))
    if rules is None:
        raise ValueError(
            "DRG grouping rules are unavailable for this discharge date."
        )

    diagnosis = normalize_code(diagnosis_code)
    procedure = normalize_code(procedure_code)

    drg_code = rules.get(
        (diagnosis, procedure)
    )

    if drg_code is None:
        raise ValueError(
            "No matching DRG grouping rule found."
        )

    return drg_code