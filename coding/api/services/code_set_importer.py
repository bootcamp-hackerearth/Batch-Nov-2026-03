"""Import ICD-10-CM, ICD-10-PCS, and MS-DRG reference files from data/ into MySQL."""

from __future__ import annotations

from pathlib import Path

from coding.api.extensions import db
from coding.api.models import CodeModel, CodeSetModel, DRGReferenceModel
from coding.reference import load_drg, load_icd10


def _default_data_dir() -> Path:
    project_root = Path(__file__).resolve().parents[3]
    return project_root / "data"


def import_drg_sets(data_dir: Path | None = None) -> dict[str, int]:
    """Import MS-DRG Table 5 text files into code_set, code, and drg_reference tables."""
    target_dir = Path(data_dir) if data_dir is not None else _default_data_dir()
    summary: dict[str, int] = {}

    try:
        print("Loading MS-DRG reference files...", flush=True)
        drg_sets = load_drg(target_dir)

        if not drg_sets:
            print("No MS-DRG files found.")
            return summary

        for drg_set_id, drg_set in drg_sets.items():
            print(f"Processing {drg_set_id}...", flush=True)

            existing = db.session.get(CodeSetModel, drg_set_id)
            if existing is None:
                db.session.add(
                    CodeSetModel(
                        code_set_id=drg_set.drg_code_set_id,
                        system="DRG",
                        version=drg_set.version,
                        effective_from=drg_set.effective_from,
                        effective_to=drg_set.effective_to,
                    )
                )
                db.session.flush()

            existing_codes = {
                row[0]
                for row in db.session.query(CodeModel.code)
                .filter_by(code_set_id=drg_set_id)
                .all()
            }
            new_codes = [
                {
                    "code_set_id": drg_set_id,
                    "code": item.code,
                    "description": item.description,
                    "billable": True,
                }
                for item in drg_set._codes.values()
                if item.code not in existing_codes
            ]
            if new_codes:
                db.session.bulk_insert_mappings(CodeModel, new_codes)

            existing_drg_refs = {
                row[0]
                for row in db.session.query(DRGReferenceModel.drg_code)
                .filter_by(code_set_id=drg_set_id)
                .all()
            }
            new_drg_refs = [
                {
                    "code_set_id": drg_set_id,
                    "drg_code": item.code,
                    "description": item.description,
                    "mdc": item.MDC or None,
                    "drg_type": item.Type or None,
                    "weight": item.Weight,
                }
                for item in drg_set._codes.values()
                if item.code not in existing_drg_refs
            ]
            if new_drg_refs:
                db.session.bulk_insert_mappings(DRGReferenceModel, new_drg_refs)

            summary[drg_set_id] = len(new_drg_refs)
            print(
                f"Inserted {len(new_drg_refs)} / {len(drg_set._codes)} DRG reference rows for {drg_set_id}",
                flush=True,
            )

        db.session.commit()
        print("MS-DRG import completed successfully!", flush=True)
        return summary

    except Exception:
        db.session.rollback()
        raise


def import_code_sets(data_dir: Path | None = None, include_drg: bool = True) -> None:
    """Import ICD-10-CM, ICD-10-PCS, and (by default) MS-DRG code sets into MySQL."""
    target_dir = Path(data_dir) if data_dir is not None else _default_data_dir()

    try:
        print("Loading ICD code sets...", flush=True)

        code_sets = load_icd10(target_dir)

        if not code_sets:
            print("No ICD code sets found.")
        else:
            for code_set_id, code_set in code_sets.items():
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
                    db.session.flush()

                existing_codes = {
                    row[0]
                    for row in db.session.query(CodeModel.code)
                    .filter_by(code_set_id=code_set_id)
                    .all()
                }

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

                batch_size = 1000
                for start in range(0, len(new_codes), batch_size):
                    batch = new_codes[start:start + batch_size]
                    db.session.bulk_insert_mappings(CodeModel, batch)
                    print(
                        f"Inserted {min(start + batch_size, len(new_codes))}"
                        f" / {len(new_codes)} codes",
                        flush=True,
                    )

            db.session.commit()
            print("ICD-10 import completed successfully!", flush=True)

    except Exception:
        db.session.rollback()
        raise

    if include_drg:
        import_drg_sets(target_dir)
