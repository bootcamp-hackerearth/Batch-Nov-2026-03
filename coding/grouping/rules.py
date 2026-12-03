from datetime import date

# Provisional Sprint 1 demonstration rules.
DRG_RULES_FY2025_APR = {
    ("I2102", "027034Z"): "322",
    ("K3530", "0DTJ4ZZ"): "399",
    ("M1711", "0SRC0J9"): "470",
    ("G911", "00160J6"): "033",
}


def normalize_code(code: str) -> str:
    return code.strip().replace(".", "").upper()


def lookup_drg(
    diagnosis_code: str,
    procedure_code: str,
    discharge_date: date,
) -> str:

    if not date(2025, 4, 1) <= discharge_date <= date(2025, 9, 30):
        raise ValueError(
            "DRG grouping rules are unavailable for this discharge date."
        )

    diagnosis = normalize_code(diagnosis_code)
    procedure = normalize_code(procedure_code)

    drg_code = DRG_RULES_FY2025_APR.get(
        (diagnosis, procedure)
    )

    if drg_code is None:
        raise ValueError(
            "No matching DRG grouping rule found."
        )

    return drg_code