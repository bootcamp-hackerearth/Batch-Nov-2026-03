from coding.extensions import db
from coding.models.reference import CodeSetModel, CodeModel


SYSTEM_MAPPING = {
    "ICD10CM": "ICD-10-CM",
    "ICD10PCS": "ICD-10-PCS",
}


def get_active_code_sets(dos):
    """Retrieve ICD-10 reference sets valid on the given date."""

    active_sets = db.session.execute(
        db.select(CodeSetModel).where(
            CodeSetModel.effective_from <= dos,
            CodeSetModel.effective_to >= dos,
            CodeSetModel.system.in_(SYSTEM_MAPPING.keys())
        )
    ).scalars().all()

    result = {}

    for code_set in active_sets:

        records = db.session.execute(
            db.select(
                CodeModel.code,
                CodeModel.description,
                CodeModel.billable
            ).where(
                CodeModel.code_set_id == code_set.code_set_id,
                CodeModel.billable.is_(True)
            )
        ).all()

        result[code_set.code_set_id] = {
            "code_set_id": code_set.code_set_id,
            "system": SYSTEM_MAPPING[code_set.system],
            "version": code_set.version,
            "effective_from": code_set.effective_from,
            "effective_to": code_set.effective_to,
            "codes": [
                {
                    "code": record.code,
                    "description": record.description,
                    "billable": record.billable,
                }
                for record in records
            ],
        }

    return result


def find_valid_code(code_set_id, code):
    """Retrieve a billable reference code."""

    return db.session.execute(
        db.select(CodeModel).where(
            CodeModel.code_set_id == code_set_id,
            CodeModel.code == code,
            CodeModel.billable.is_(True)
        )
    ).scalar_one_or_none()


def find_related_codes(code_set_id, code, limit=3):
    """Retrieve alternative billable codes from the same family."""

    return db.session.execute(
        db.select(CodeModel.code).where(
            CodeModel.code_set_id == code_set_id,
            CodeModel.code.startswith(code[:3]),
            CodeModel.code != code,
            CodeModel.billable.is_(True)
        ).order_by(
            CodeModel.code
        ).limit(limit)
    ).scalars().all()

def find_valid_code_by_date(code, code_type, dos):
    """Retrieve a billable code valid for the given type and date."""

    type_mapping = {
        "dx": "ICD10CM",
        "px": "ICD10PCS",
    }

    system = type_mapping.get(code_type)

    if system is None or dos is None:
        return None

    if not isinstance(code, str) or not code.strip():
        return None

    normalized_code = code.strip().replace(".", "").upper()

    return db.session.execute(
        db.select(CodeModel)
        .join(
            CodeSetModel,
            CodeModel.code_set_id == CodeSetModel.code_set_id
        )
        .where(
            CodeModel.code == normalized_code,
            CodeModel.billable.is_(True),
            CodeSetModel.system == system,
            CodeSetModel.effective_from <= dos,
            CodeSetModel.effective_to >= dos
        )
        .order_by(
            CodeSetModel.effective_from.desc(),
            CodeSetModel.code_set_id.asc()
        )
        .limit(1)
    ).scalar_one_or_none()