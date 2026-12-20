from pathlib import Path
from coding.reference.load_code_sets import load_icd10
from coding.reference.drg_loader import load_drg
from .extensions import db
from .models import CodeSetModel, CodeModel


def seed_codes(data_dir=Path("data")):
    inserted = skipped = 0
    code_sets = []
    for cs in load_icd10(data_dir).values():
        system = {"ICD-10-CM": "ICD10CM", "ICD-10-PCS": "ICD10PCS"}.get(cs.system)
        if not system:
            continue
        code_sets.append(
            (
                cs.code_set_id,
                system,
                cs.version,
                cs.effective_from,
                cs.effective_to,
                cs._codes,
            )
        )
    for cs in load_drg(data_dir).values():
        code_sets.append(
            (
                cs.drg_code_set_id,
                "DRG",
                cs.version,
                cs.effective_from,
                cs.effective_to,
                cs._codes,
            )
        )
    for set_id, system, version, starts, ends, source_codes in code_sets:
        model = db.session.get(CodeSetModel, set_id)
        if model is None:
            model = CodeSetModel(
                code_set_id=set_id,
                system=system,
                version=version,
                effective_from=starts,
                effective_to=ends,
            )
            db.session.add(model)
            db.session.flush()
        existing = {
            row[0]
            for row in db.session.query(CodeModel.code)
            .filter_by(code_set_id=set_id)
            .all()
        }
        pending = [
            CodeModel(
                code_set_id=set_id,
                code=item.code,
                description=item.description[:512],
                billable=bool(getattr(item, "billable", True)),
            )
            for item in source_codes.values()
            if item.code not in existing
        ]
        skipped += len(source_codes) - len(pending)
        for offset in range(0, len(pending), 2000):
            batch = pending[offset : offset + 2000]
            db.session.bulk_save_objects(batch)
            inserted += len(batch)
    db.session.commit()
    return {"inserted": inserted, "skipped": skipped}
