
from coding import create_app
from coding.extensions import db

from coding.grouping.rules import (
    DRG_RULES_FY2025_APR,
    normalize_code,
)

from coding.models.drg import (
    DRGCodeSetModel,
    DRGCodeModel,
    DRGRuleModel,
)

from coding.reference.repository import find_valid_code_by_date


def seed_drg_rules():

    rule_sets = {
        "drg_fy2025_apr": DRG_RULES_FY2025_APR
    }

    total_rules = 0

    try:

        for set_id, rules in rule_sets.items():

            code_set = db.session.get(
                DRGCodeSetModel,
                set_id
            )

            if code_set is None:
                raise ValueError(
                    f"DRG reference set not found: {set_id}"
                )

            for (diagnosis, procedure), drg in rules.items():

                diagnosis = normalize_code(diagnosis)
                procedure = normalize_code(procedure)

                diagnosis_record = find_valid_code_by_date(
                    diagnosis,
                    "dx",
                    code_set.effective_from
                )

                procedure_record = find_valid_code_by_date(
                    procedure,
                    "px",
                    code_set.effective_from
                )

                drg_record = db.session.get(
                    DRGCodeModel,
                    (set_id, drg)
                )

                if diagnosis_record is None:
                    raise ValueError(
                        f"Invalid diagnosis code: {diagnosis}"
                    )

                if procedure_record is None:
                    raise ValueError(
                        f"Invalid procedure code: {procedure}"
                    )

                if drg_record is None:
                    raise ValueError(
                        f"Invalid DRG code: {drg}"
                    )

                if drg_record.relative_weight is None:
                    raise ValueError(
                        f"Missing relative weight for DRG: {drg}"
                    )

                existing_rule = db.session.get(
                    DRGRuleModel,
                    (set_id, diagnosis, procedure)
                )

                if existing_rule is None:

                    db.session.add(
                        DRGRuleModel(
                            drg_code_set_id=set_id,
                            diagnosis_code=diagnosis,
                            procedure_code=procedure,
                            drg_code=drg
                        )
                    )

                    print(
                        f"Inserted: {diagnosis} + "
                        f"{procedure} -> DRG {drg}"
                    )

                elif existing_rule.drg_code != drg:

                    raise ValueError(
                        f"Conflicting DRG rule: "
                        f"{diagnosis} + {procedure}"
                    )

                else:

                    print(
                        f"Already exists: {diagnosis} + "
                        f"{procedure} -> DRG {drg}"
                    )

                total_rules += 1

        db.session.commit()

        print("\nDRG rule import completed successfully.")
        print("Total rules processed:", total_rules)

    except Exception:

        db.session.rollback()
        raise


if __name__ == "__main__":

    app = create_app()

    with app.app_context():
        seed_drg_rules()
