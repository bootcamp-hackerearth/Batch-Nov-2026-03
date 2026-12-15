
from pathlib import Path

from coding.api.extensions import db
from coding.api.models import CodeSetModel, CodeModel
from coding.reference import load_icd10


def import_code_sets():

    project_root = Path(__file__).resolve().parents[3]
    data_dir = project_root / "data"

    try:
        print("Loading ICD code sets...", flush=True)

        code_sets = load_icd10(data_dir)

        # Select only ICD-10-CM FY2025 April
        selected = {
            code_set_id: code_set
            for code_set_id, code_set in code_sets.items()
            if code_set_id == "icd10pcs_fy2027_oct"
        }

        if not selected:
            print("FY2025 April CM code set not found.")
            return

        for code_set_id, code_set in selected.items():

            print(f"Processing {code_set_id}...", flush=True)

            existing = db.session.get(CodeSetModel, code_set_id)

            if existing is None:
                db.session.add(
                    CodeSetModel(
                        code_set_id=code_set.code_set_id,
                        system=code_set.system,
                        version=code_set.version,
                        effective_from=code_set.effective_from,
                        effective_to=code_set.effective_to,
                    )
                )

            # Fetch existing codes once
            existing_codes = {
                row[0]
                for row in db.session.query(CodeModel.code)
                .filter_by(code_set_id=code_set_id)
                .all()
            }

            # Prepare only missing codes
            new_codes = [
                {
                    "code_set_id": code_set_id,
                    "code": item.code,
                    "description": item.description,
                    "billable": item.billable,
                }
                for item in code_set._codes.values()
                if item.code not in existing_codes
            ]

            # Insert in batches of 1000
            batch_size = 1000

            for start in range(0, len(new_codes), batch_size):
                batch = new_codes[start:start + batch_size]

                db.session.bulk_insert_mappings(CodeModel, batch)

                print(
                    f"Inserted {min(start + batch_size, len(new_codes))}"
                    f" / {len(new_codes)} codes",
                    flush=True
                )

        db.session.commit()

        print("Import completed successfully!")

    except Exception:
        db.session.rollback()
        raise
