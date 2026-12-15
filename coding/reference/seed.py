from pathlib import Path

from sqlalchemy.dialects.mysql import insert

from coding.extensions import db
from coding.models.reference import CodeSetModel, CodeModel
from coding.reference.load_code_sets import load_icd10


BASE_DIR = Path(__file__).resolve().parents[2] / "data"
BATCH_SIZE = 2000


def seed_reference_data():
    code_sets = load_icd10(BASE_DIR)

    if not code_sets:
        raise RuntimeError("No ICD-10 reference data found.")

    total_codes = 0

    try:
        for code_set in code_sets.values():

            db.session.merge(
                CodeSetModel(
                    code_set_id=code_set.code_set_id,
                    system=code_set.system.replace("-", ""),
                    version=code_set.version,
                    effective_from=code_set.effective_from,
                    effective_to=code_set.effective_to,
                )
            )

            db.session.flush()

            records = [
                {
                    "code_set_id": code_set.code_set_id,
                    "code": item.code,
                    "description": item.description,
                    "billable": item.billable,
                }
                for item in code_set._codes.values()
            ]

            for start in range(0, len(records), BATCH_SIZE):
                batch = records[start:start + BATCH_SIZE]

                stmt = insert(CodeModel).values(batch)

                stmt = stmt.on_duplicate_key_update(
                    description=stmt.inserted.description,
                    billable=stmt.inserted.billable,
                )

                db.session.execute(stmt)

            total_codes += len(records)

            print(
                f"Imported {code_set.code_set_id}: "
                f"{len(records)} codes"
            )

        db.session.commit()

        print("\nReference data import successful.")
        print(f"Total code sets: {len(code_sets)}")
        print(f"Total codes processed: {total_codes}")

    except Exception:
        db.session.rollback()
        raise


if __name__ == "__main__":
    from coding import create_app

    app = create_app()

    with app.app_context():
        seed_reference_data()