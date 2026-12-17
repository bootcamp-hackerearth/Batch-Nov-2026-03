"""Database seeder for loading ICD-10-CM, ICD-10-PCS, and MS-DRG reference sets."""

from __future__ import annotations

from pathlib import Path

from coding.reference.drg_loader import load_drg
from coding.reference.load_code_sets import load_icd10
from extensions import db
from models import Code, CodeSet

BATCH_SIZE = 2000

_SYSTEM_MAP = {
    "ICD-10-CM": "ICD10CM",
    "ICD-10-PCS": "ICD10PCS",
}


def seed_reference_codes(data_dir: Path = Path("data")) -> tuple[int, int]:
    """Load ICD-10 and MS-DRG files into code_set and code tables."""
    sets_added = 0
    codes_added = 0

    icd10_sets = load_icd10(data_dir)
    for cs_id, cs in icd10_sets.items():
        if db.session.get(CodeSet, cs_id) is None:
            db.session.add(
                CodeSet(
                    code_set_id=cs_id,
                    system=_SYSTEM_MAP.get(cs.system, cs.system),
                    version=cs.version,
                    effective_from=cs.effective_from,
                    effective_to=cs.effective_to,
                )
            )
            sets_added += 1
            db.session.flush()

            batch: list[Code] = []
            for code_obj in cs._codes.values():
                batch.append(
                    Code(
                        code_set_id=cs_id,
                        code=code_obj.code,
                        description=code_obj.description[:512],
                        billable=code_obj.billable,
                    )
                )
                if len(batch) >= BATCH_SIZE:
                    db.session.bulk_save_objects(batch)
                    codes_added += len(batch)
                    batch.clear()
            if batch:
                db.session.bulk_save_objects(batch)
                codes_added += len(batch)

    drg_sets = load_drg(data_dir)
    for drg_id, ds in drg_sets.items():
        if db.session.get(CodeSet, drg_id) is None:
            db.session.add(
                CodeSet(
                    code_set_id=drg_id,
                    system="DRG",
                    version=ds.version,
                    effective_from=ds.effective_from,
                    effective_to=ds.effective_to,
                )
            )
            sets_added += 1
            db.session.flush()

            batch = [
                Code(
                    code_set_id=drg_id,
                    code=drg_obj.code,
                    description=drg_obj.description[:512],
                    billable=True,
                )
                for drg_obj in ds._codes.values()
            ]
            if batch:
                db.session.bulk_save_objects(batch)
                codes_added += len(batch)

    db.session.commit()
    return sets_added, codes_added
