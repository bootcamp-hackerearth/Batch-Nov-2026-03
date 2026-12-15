from pathlib import Path
from sqlalchemy import insert
from extensions import db
from coding.models import CodeSet, Code
from coding.reference.load_code_sets import load_icd10


def seed_reference():
    data_dir = Path(__file__).resolve().parents[2] / "data"
    code_sets = load_icd10(data_dir)

    if not code_sets:
        raise ValueError("No reference data found")

    try:
        for cs in code_sets.values():

            existing = db.session.get(CodeSet, cs.code_set_id)

            if existing is not None:
                count = Code.query.filter_by(
                    code_set_id=cs.code_set_id
                ).count()

                if count != len(cs._codes):
                    raise ValueError(
                        f"Incomplete reference set: {cs.code_set_id}"
                    )

                print(f"Already loaded: {cs.code_set_id}")
                continue

            code_set = CodeSet(
                code_set_id=cs.code_set_id,
                system=cs.system,
                version=cs.version,
                effective_from=cs.effective_from,
                effective_to=cs.effective_to
            )

            db.session.add(code_set)
            db.session.flush()

            batch = []

            for item in cs._codes.values():
                batch.append({
                    "code_set_id": cs.code_set_id,
                    "code": item.code,
                    "description": item.description,
                    "billable": item.billable
                })

                if len(batch) >= 5000:
                    db.session.execute(insert(Code), batch)
                    batch.clear()

            if batch:
                db.session.execute(insert(Code), batch)

            print(f"Loaded {cs.code_set_id}: {len(cs._codes)} codes")

        db.session.commit()
        print("Reference data loaded successfully")

    except Exception:
        db.session.rollback()
        raise


if __name__ == "__main__":
    from app import create_app

    app = create_app()

    with app.app_context():
        seed_reference()