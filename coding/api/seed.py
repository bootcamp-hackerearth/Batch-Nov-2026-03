from pathlib import Path
from coding.reference.load_code_sets import load_icd10
from coding.reference.drg_loader import load_drg
from .extensions import db
from .models import CodeSetModel, CodeModel

def seed_codes(data_dir=Path("data")):
    count=0
    for cs in load_icd10(data_dir).values():
        if not db.session.get(CodeSetModel,cs.code_set_id):
            db.session.add(CodeSetModel(code_set_id=cs.code_set_id,system=cs.system,version=cs.version,effective_from=cs.effective_from,effective_to=cs.effective_to))
        rows=[CodeModel(code_set_id=cs.code_set_id,code=c.code,description=c.description[:512],billable=c.billable) for c in cs._codes.values()]
        for i in range(0,len(rows),2000): db.session.bulk_save_objects(rows[i:i+2000]);count+=len(rows[i:i+2000])
    for cs in load_drg(data_dir).values():
        if not db.session.get(CodeSetModel,cs.drg_code_set_id): db.session.add(CodeSetModel(code_set_id=cs.drg_code_set_id,system="DRG",version=cs.version,effective_from=cs.effective_from,effective_to=cs.effective_to))
        rows=[CodeModel(code_set_id=cs.drg_code_set_id,code=c.code,description=c.description[:512],billable=True) for c in cs._codes.values()]
        for i in range(0,len(rows),2000): db.session.bulk_save_objects(rows[i:i+2000]);count+=len(rows[i:i+2000])
    db.session.commit();return count
