import csv
import re
from pathlib import Path


DEFAULT_RULES_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "drg_rules"
    / "drg_cases.csv"
)

REQUIRED_COLUMNS = {
    "drg_code_set_id",
    "diagnosis_code",
    "procedure_code",
    "drg_code",
}


class DRGRuleValidationError(ValueError):
    """Raised when a DRG rules dataset is invalid."""


def load_drg_rules(path=DEFAULT_RULES_PATH):

    path = Path(path)

    if not path.is_file():

        raise DRGRuleValidationError(
            f"DRG rules file not found: {path}"
        )

    rule_sets = {}

    with path.open(
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.DictReader(file, strict=True)

        headers = reader.fieldnames or []

        if (
            set(headers) != REQUIRED_COLUMNS
            or len(headers) != len(REQUIRED_COLUMNS)
        ):

            raise DRGRuleValidationError(
                "Invalid DRG rules CSV columns."
            )

        for row in reader:

            line_number = reader.line_num

            if None in row or any(
                value is None for value in row.values()
            ):

                raise DRGRuleValidationError(
                    f"Malformed CSV row at line {line_number}."
                )

            set_id = row["drg_code_set_id"].strip()

            diagnosis = (
                row["diagnosis_code"]
                .strip()
                .replace(".", "")
                .upper()
            )

            procedure = (
                row["procedure_code"]
                .strip()
                .upper()
            )

            drg = row["drg_code"].strip()

            if not re.fullmatch(
                r"drg_fy20\d{2}_(apr|oct)", set_id
            ):

                raise DRGRuleValidationError(
                    f"Invalid DRG code set at line {line_number}."
                )

            if not re.fullmatch(
                r"[A-Z][0-9][A-Z0-9]{1,5}", diagnosis
            ):

                raise DRGRuleValidationError(
                    f"Invalid diagnosis code at line {line_number}."
                )

            if not re.fullmatch(
                r"[0-9A-HJ-NP-Z]{7}", procedure
            ):

                raise DRGRuleValidationError(
                    f"Invalid procedure code at line {line_number}."
                )

            if not re.fullmatch(r"[0-9]{3}", drg):

                raise DRGRuleValidationError(
                    f"Invalid DRG code at line {line_number}."
                )

            rules = rule_sets.setdefault(set_id, {})

            key = (diagnosis, procedure)

            if key in rules:

                if rules[key] != drg:

                    raise DRGRuleValidationError(
                        f"Conflicting DRG rule at line {line_number}."
                    )

                raise DRGRuleValidationError(
                    f"Duplicate DRG rule at line {line_number}."
                )

            rules[key] = drg

    if not rule_sets:

        raise DRGRuleValidationError(
            "DRG rules dataset is empty."
        )

    return rule_sets
