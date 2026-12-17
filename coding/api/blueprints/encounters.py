"""HTTP endpoints for encounter intake, editing, coding, and DRG grouping."""

from datetime import datetime, timezone
from uuid import UUID, uuid4
from flask import Blueprint, jsonify, request
from flask.typing import ResponseReturnValue
from ..extensions import db
from ..models import EncounterModel, NoteModel
from coding.finalise.checks import FinalCode
from ..services.patient_adapter import PatientPayloadError, parse_patient_payload

bp = Blueprint("encounters", __name__)


def _missing(enc_id: str) -> EncounterModel | None:
    """Return an encounter when it exists.

    Args:
        enc_id: Encounter identifier to look up.

    Returns:
        The matching encounter, or None when no row exists.
    """
    item = db.session.get(EncounterModel, enc_id)
    return item


@bp.post("/encounters")
def create_encounter() -> ResponseReturnValue:
    """Validate and store a patient encounter and its clinical notes."""
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify(error="Malformed JSON"), 400
    try:
        data = parse_patient_payload(payload)
    except PatientPayloadError as exc:
        return jsonify(error=str(exc)), 400
    e = data["encounter"]
    for key in ("patient_ref", "payer"):
        if not isinstance(e.get(key), str) or not e[key].strip():
            return jsonify(error=f"{key} is required"), 400
    if e["setting"] not in ("inpatient", "outpatient"):
        return jsonify(error="Invalid setting"), 400
    if e["setting"] == "inpatient" and not e.get("discharge_date"):
        return jsonify(error="Inpatient discharge_date is required"), 422
    if not e.get("dos"):
        return jsonify(error="date_of_service is required"), 400
    enc_id = e.get("enc_id") or str(uuid4())
    try:
        parsed_id = UUID(enc_id)
        if parsed_id.version != 4:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return jsonify(error="enc_id must be a UUIDv4"), 400
    if db.session.get(EncounterModel, str(parsed_id)) is not None:
        return jsonify(error="Encounter ID already exists"), 409
    enc = EncounterModel(
        enc_id=str(parsed_id),
        patient_ref=e["patient_ref"],
        setting=e["setting"],
        admit_date=e.get("admit_date"),
        discharge_date=e.get("discharge_date"),
        dos=e["dos"],
        payer=e["payer"],
    )
    for item in data["notes"]:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("text"), str)
            or not item["text"].strip()
        ):
            return jsonify(error="Each note needs non-empty text"), 400
        if item.get("author_role", "other") not in ("physician", "nurse", "other"):
            return jsonify(error="Invalid note author_role"), 400
        if item.get("enc_id") and item["enc_id"] != str(parsed_id):
            return jsonify(error="Note enc_id does not match encounter"), 400
        try:
            signed = (
                datetime.fromisoformat(item["signed_at"].replace("Z", "+00:00"))
                if item.get("signed_at")
                else datetime.now(timezone.utc)
            )
            if signed.tzinfo is not None:
                signed = signed.astimezone(timezone.utc).replace(tzinfo=None)
        except (ValueError, TypeError, AttributeError):
            return jsonify(error="Invalid note signed_at"), 400
        note_id = item.get("note_id") or str(uuid4())
        try:
            parsed_note_id = UUID(note_id)
            if parsed_note_id.version != 4:
                raise ValueError
        except (ValueError, TypeError, AttributeError):
            return jsonify(error="note_id must be a UUIDv4"), 400
        enc.notes.append(
            NoteModel(
                note_id=str(parsed_note_id),
                author_role=item.get("author_role", "other"),
                text=item["text"],
                signed_at=signed,
            )
        )
    db.session.add(enc)
    db.session.commit()
    return jsonify(enc_id=enc.enc_id), 201


@bp.get("/encounters")
def list_encounters() -> ResponseReturnValue:
    """Return encounters ordered by date of service, newest first."""
    return jsonify(
        [
            e.to_dict()
            for e in EncounterModel.query.order_by(EncounterModel.dos.desc()).all()
        ]
    )


@bp.get("/encounters/<enc_id>")
def get_encounter(enc_id: str) -> ResponseReturnValue:
    """Return one encounter and its notes, or a not-found response.

    Args:
        enc_id: Encounter identifier to retrieve.
    """
    e = _missing(enc_id)
    if e is None:
        return jsonify(error="Encounter not found"), 404
    return jsonify({**e.to_dict(), "notes": [n.to_dict() for n in e.notes]})  # type: ignore[attr-defined]


@bp.put("/encounters/<enc_id>")
def update_encounter(enc_id: str) -> ResponseReturnValue:
    """Update supported encounter fields from a JSON object.

    Args:
        enc_id: Encounter identifier to update.
    """
    e = _missing(enc_id)
    if e is None:
        return jsonify(error="Encounter not found"), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="JSON object required"), 400
    if "setting" in payload and payload["setting"] not in ("inpatient", "outpatient"):
        return jsonify(error="Invalid setting"), 400
    if "status" in payload and payload["status"] not in (
        "open",
        "suggested",
        "queried",
        "coded",
        "final",
        "grouped",
    ):
        return jsonify(error="Invalid status"), 400
    for key in ("patient_ref", "payer"):
        if key in payload and (
            not isinstance(payload[key], str) or not payload[key].strip()
        ):
            return jsonify(error=f"Invalid {key}"), 400
    for key in ("patient_ref", "payer", "status", "setting"):
        if key in payload:
            setattr(e, key, payload[key])
    for key in ("dos", "admit_date", "discharge_date"):
        if key in payload:
            try:
                setattr(
                    e,
                    key,
                    (
                        datetime.fromisoformat(payload[key]).date()
                        if payload[key]
                        else None
                    ),
                )
            except (ValueError, TypeError):
                return jsonify(error=f"Invalid {key}"), 400
    db.session.commit()
    return jsonify(e.to_dict())


@bp.delete("/encounters/<enc_id>")
def delete_encounter(enc_id: str) -> ResponseReturnValue:
    """Delete an encounter and its dependent records.

    Args:
        enc_id: Encounter identifier to delete.
    """
    e = _missing(enc_id)
    if e is None:
        return jsonify(error="Encounter not found"), 404
    db.session.delete(e)
    db.session.commit()
    return "", 204


@bp.post("/encounters/<enc_id>/finalise")
def finalise(enc_id: str) -> ResponseReturnValue:
    """Validate and persist the coder's final diagnosis and procedure codes.

    Args:
        enc_id: Encounter identifier to finalize.
    """
    from coding.finalise.checks import (
        FinalCode,
        FinalisationError,
        validate_finalisation,
    )
    from ..models import SuggestionModel, QueryModel, FinalCodeModel

    e = _missing(enc_id)
    if e is None:
        return jsonify(error="Encounter not found"), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="JSON object required"), 400
    items = data.get("final_codes")
    if not isinstance(items, list):
        return jsonify(error="final_codes list is required"), 400
    codes = []
    for item in items:
        if (
            not isinstance(item, dict)
            or not item.get("code")
            or item.get("type") not in ("dx", "px")
        ):
            return jsonify(error="Invalid final code"), 400
        codes.append(
            FinalCode(
                encounter_id=enc_id,
                code=item["code"],
                code_type="ICD-10-CM" if item["type"] == "dx" else "ICD-10-PCS",
                seq=item.get("seq", 0),
                poa=item.get("poa"),
                is_principal=item.get("seq") == 1,
            )
        )
    from ..models import CodeModel, CodeSetModel

    def valid(code: str, dos: object) -> bool:
        """Check that a billable code is valid on the service date."""
        return (
            CodeModel.query.join(CodeSetModel)
            .filter(
                CodeModel.code == code,
                CodeModel.billable.is_(True),
                CodeSetModel.effective_from <= dos,
                CodeSetModel.effective_to >= dos,
            )
            .first()
            is not None
        )

    for final_code in codes:
        expected_system = (
            "ICD10CM" if final_code.code_type == "ICD-10-CM" else "ICD10PCS"
        )
        match = (
            CodeModel.query.join(CodeSetModel)
            .filter(
                CodeModel.code == final_code.code.replace(".", "").strip().upper(),
                CodeSetModel.system == expected_system,
                CodeModel.billable.is_(True),
                CodeSetModel.effective_from <= e.dos,
                CodeSetModel.effective_to >= e.dos,
            )
            .first()
        )
        if match is None:
            return (
                jsonify(
                    error=f"Code '{final_code.code}' is not a billable {expected_system} code valid for date of service"
                ),
                422,
            )
    try:
        validate_finalisation(
            e,
            SuggestionModel.query.filter_by(enc_id=enc_id).all(),
            QueryModel.query.filter_by(enc_id=enc_id).all(),
            codes,
            code_validator=valid,
        )
    except FinalisationError as exc:
        return jsonify(error=str(exc)), 422
    FinalCodeModel.query.filter_by(enc_id=enc_id).delete()
    for item in codes:
        db.session.add(
            FinalCodeModel(
                enc_id=enc_id,
                seq=item.seq,
                code=item.code,
                type="dx" if item.code_type == "ICD-10-CM" else "px",
                poa=item.poa,
            )
        )
    e.status = "final"
    db.session.commit()
    return jsonify(status="final")


@bp.post("/encounters/<enc_id>/group")
def group(enc_id: str) -> ResponseReturnValue:
    """Assign and persist an MS-DRG for a finalized inpatient encounter.

    Args:
        enc_id: Finalized encounter identifier to group.
    """
    from datetime import datetime, timezone
    from ..models import FinalCodeModel, DRGResultModel
    from coding.grouping.drg import group_final_codes, DRGGroupingError

    e = _missing(enc_id)
    if e is None:
        return jsonify(error="Encounter not found"), 404
    if not e.discharge_date:
        return jsonify(error="Discharge date required"), 422
    context = request.get_json(silent=True)
    if context is None:
        context = {}
    if not isinstance(context, dict):
        return jsonify(error="JSON object required"), 400
    unknown = set(context) - {"age", "sex", "discharge_status"}
    if unknown:
        return (
            jsonify(error=f"Unsupported grouper fields: {', '.join(sorted(unknown))}"),
            400,
        )
    for key, allowed in (("age", None), ("sex", (0, 1, 2)), ("discharge_status", None)):
        if key in context and (
            isinstance(context[key], bool) or not isinstance(context[key], int)
        ):
            return jsonify(error=f"{key} must be an integer"), 400
        if key == "age" and key in context and not 0 <= context[key] <= 124:
            return jsonify(error="age must be between 0 and 124"), 422
        if (
            key == "sex"
            and key in context
            and allowed is not None
            and context[key] not in allowed
        ):
            return jsonify(error="sex must be 0, 1, or 2"), 422
    codes = [
        FinalCode(
            encounter_id=e.enc_id,
            code=x.code,
            code_type="ICD-10-CM" if x.type == "dx" else "ICD-10-PCS",
            seq=x.seq,
            poa=x.poa,
            is_principal=x.seq == 1,
        )
        for x in FinalCodeModel.query.filter_by(enc_id=enc_id).all()
    ]
    try:
        result = group_final_codes(
            enc_id, e.status, e.discharge_date, e.setting, codes, claim_context=context
        )
    except (DRGGroupingError, ValueError) as exc:
        return jsonify(error=str(exc)), 422
    db.session.merge(
        DRGResultModel(
            enc_id=enc_id,
            drg_code=result.drg_code,
            drg_version=result.drg_version,
            grouped_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
    )
    e.status = "grouped"
    db.session.commit()
    return jsonify(
        {
            "status": "grouped",
            "drg_code": result.drg_code,
            "drg_version": result.drg_version,
        }
    )
