from datetime import date

# Provisional Sprint 1 / Sprint 2 demonstration rules (20 verified FY2025-APR cases).
DRG_RULES_FY2025_APR = {
    ("I2102", "027034Z"): "322",
    ("K3530", "0DTJ4ZZ"): "399",
    ("M1711", "0SRC0J9"): "470",
    ("G911", "00160J6"): "033",
    ("J189", "0BB38ZX"): "195",
    ("I5023", "02H63JZ"): "293",
    ("A419", "03HY32Z"): "872",
    ("K8000", "0FT44ZZ"): "419",
    ("J441", "0BH17EZ"): "192",
    ("J4521", "0BH18EZ"): "203",
    ("I639", "009U3ZX"): "066",
    ("S72001A", "0QS604Z"): "482",
    ("E1110", "3E033VJ"): "639",
    ("N179", "5A1D70Z"): "684",
    ("I480", "02583ZZ"): "310",
    ("L03115", "0JB60ZZ"): "603",
    ("I2510", "02100Z9"): "236",
    ("K922", "0DJ08ZZ"): "379",
    ("J9601", "5A1945Z"): "208",
    ("N390", "0T9B7ZX"): "690",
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

    drg_code = DRG_RULES_FY2025_APR.get((diagnosis, procedure))
    if drg_code is None:
        raise ValueError("No matching DRG grouping rule found.")

    return drg_code
