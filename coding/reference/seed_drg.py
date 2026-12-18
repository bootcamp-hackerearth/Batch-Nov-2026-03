
from pathlib import Path
from decimal import Decimal

from sqlalchemy.dialects.mysql import insert

from coding import create_app
from coding.extensions import db
from coding.models.drg import DRGCodeSetModel, DRGCodeModel
from coding.reference.drg_loader import load_drg


BASE_DIR = Path(__file__).resolve().parents[2] / "data"


def seed_drg_reference():

    drg_sets = load_drg(BASE_DIR)

    if not drg_sets:
        raise ValueError("No DRG reference sets available.")

    total_codes = 0

    try:

        for set_id, drg_set in drg_sets.items():

            folder_name = set_id.removeprefix("drg_")

            source_files = sorted(
                (BASE_DIR / "ms-drg" / folder_name).glob("*.txt")
            )

            source_file = ", ".join(
                file.name for file in source_files
            )

            db.session.merge(
                DRGCodeSetModel(
                    drg_code_set_id=set_id,
                    version=drg_set.version,
                    effective_from=drg_set.effective_from,
                    effective_to=drg_set.effective_to,
                    source_file=source_file,
                )
            )

            db.session.flush()

            records = []

            for item in drg_set._codes.values():

                records.append({
                    "drg_code_set_id": set_id,
                    "drg_code": item.code,
                    "description": item.description,
                    "mdc": item.MDC or None,
                    "drg_type": item.Type or None,
                    "relative_weight": (
                        Decimal(str(item.Weight))
                        if item.Weight is not None
                        else None
                    ),
                })

            if records:

                statement = insert(
                    DRGCodeModel.__table__
                ).values(records)

                statement = statement.on_duplicate_key_update(
                    description=statement.inserted.description,
                    mdc=statement.inserted.mdc,
                    drg_type=statement.inserted.drg_type,
                    relative_weight=statement.inserted.relative_weight,
                )

                db.session.execute(statement)

            total_codes += len(records)

            print(
                f"Processed {set_id}: "
                f"{len(records)} DRG codes"
            )

        db.session.commit()

        print("\nDRG reference import completed successfully.")
        print(f"Total reference sets: {len(drg_sets)}")
        print(f"Total DRG codes processed: {total_codes}")

    except Exception:

        db.session.rollback()
        raise


if __name__ == "__main__":

    app = create_app()

    with app.app_context():
        seed_drg_reference()
