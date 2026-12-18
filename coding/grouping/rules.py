from datetime import date

from coding.reference.drg_rule_loader import load_drg_rules


def normalize_code(code: str) -> str:

    return code.strip().replace(".", "").upper()


def get_drg_rule_set_id(discharge_date: date) -> str:

    if not isinstance(discharge_date, date):

        raise ValueError(
            "A valid discharge date is required."
        )

    if discharge_date.month >= 10:

        fiscal_year = discharge_date.year + 1
        period = "oct"

    elif discharge_date.month >= 4:

        fiscal_year = discharge_date.year
        period = "apr"

    else:

        fiscal_year = discharge_date.year
        period = "oct"

    return f"drg_fy{fiscal_year}_{period}"


def lookup_drg(
    diagnosis_code: str,
    procedure_code: str,
    discharge_date: date,
) -> str:

    set_id = get_drg_rule_set_id(discharge_date)

    rule_sets = load_drg_rules()

    rules = rule_sets.get(set_id)

    if rules is None:

        raise ValueError(
            "DRG grouping rules are unavailable "
            "for this discharge date."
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
