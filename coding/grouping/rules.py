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


# Restricted to one principal diagnosis, no other diagnoses or procedures.
# These entries were checked in both CMS manuals listed in DRG_CASES.md.
_SINGLE_DX = {
    "J411": "192", "J418": "192", "J42": "192", "J431": "192", "J432": "192",
    "J120": "195", "J121": "195", "J122": "195", "J123": "195", "J189": "195",
    "J200": "203", "J201": "203", "J202": "203", "J203": "203", "J204": "203",
    "R042": "204", "R051": "204", "R052": "204", "R053": "204", "R059": "204",
}

SINGLE_DX_BY_VERSION = {
    "FY2025-APR": _SINGLE_DX.copy(),
    "FY2026-OCT": _SINGLE_DX.copy(),
}


def lookup_single_dx(code: str, discharge_date: date):
    version = release_for(discharge_date)
    return SINGLE_DX_BY_VERSION.get(version, {}).get(normalize_code(code))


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