from datetime import datetime, timezone
from types import SimpleNamespace
from flask import Blueprint, jsonify, request
from sqlalchemy import or_
from extensions import db
from coding.models import (
    Encounter, Suggestion, Query, CodeSet, Code, FinalCode
)
from coding.finalise.checks import (
    FinalCode as DomainFinalCode,
    FinalisationError,
    finalise_encounter
)


finalisation_bp = Blueprint(
    "finalisation",
    __name__,
    url_prefix="/api/v1"
)


@finalisation_bp.post("/encounters/<enc_id>/finalise")
def finalise(enc_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    encounter = db.session.get(Encounter, enc_id)

    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.status in ["final", "grouped"]:
        return jsonify({"error": "Encounter already finalised"}), 409

    codes = data.get("codes")

    if not isinstance(codes, list) or not codes:
        return jsonify({"error": "Final codes are required"}), 422

    dos = (
        encounter.dos or encounter.discharge_date
        if encounter.setting == "inpatient"
        else encounter.dos
    )

    if dos is None:
        return jsonify({"error": "Date of service is missing"}), 422

    suggestions = Suggestion.query.filter_by(enc_id=enc_id).all()
    queries = Query.query.filter_by(enc_id=enc_id).all()

    if any(q.status != "closed" for q in queries):
        return jsonify({"error": "Unresolved clinician queries"}), 422

    if encounter.status != "coded":
        return jsonify({
            "error": "Encounter must be coded before finalisation"
        }), 422

    try:
        final_codes = []
        domain_codes = []

        for index, item in enumerate(codes, start=1):
            if not isinstance(item, dict):
                raise FinalisationError("Invalid code entry")

            code = item.get("code")
            code_type = item.get("type")
            poa = item.get("poa")
            seq = item.get("seq", index)
            is_principal = item.get("is_principal", seq == 1)

            if not isinstance(code, str) or not code.strip():
                raise FinalisationError("Code is required")

            if code_type not in ["dx", "px"]:
                raise FinalisationError("Invalid code type")

            if type(seq) is not int or seq != index:
                raise FinalisationError("Invalid code sequence")

            if not isinstance(is_principal, bool):
                raise FinalisationError("Invalid principal indicator")

            if is_principal and code_type != "dx":
                raise FinalisationError(
                    "Principal code must be a diagnosis"
                )

            if poa is not None and poa not in ["Y", "N", "U", "W"]:
                raise FinalisationError("Invalid POA indicator")

            if code_type == "px" and poa is not None:
                raise FinalisationError("Procedure codes cannot have POA")

            code = code.replace(".", "").strip().upper()

            system = (
                "ICD-10-CM" if code_type == "dx"
                else "ICD-10-PCS"
            )

            valid_code = (
                db.session.query(Code)
                .join(
                    CodeSet,
                    Code.code_set_id == CodeSet.code_set_id
                )
                .filter(
                    Code.code == code,
                    Code.billable.is_(True),
                    CodeSet.system == system,
                    CodeSet.effective_from <= dos,
                    or_(
                        CodeSet.effective_to >= dos,
                        CodeSet.effective_to.is_(None)
                    )
                )
                .first()
            )

            if valid_code is None:
                raise FinalisationError(
                    f"Code {code} is not valid for DOS {dos}"
                )

            domain_codes.append(DomainFinalCode(
                encounter_id=enc_id,
                code=code,
                code_type=system,
                seq=seq,
                poa=poa,
                is_principal=is_principal
            ))

            final_codes.append(FinalCode(
                enc_id=enc_id,
                seq=seq,
                code=code,
                type=code_type,
                poa=poa
            ))

        target = SimpleNamespace(
            enc_id=enc_id,
            dos=dos,
            patient_type=encounter.setting,
            status=encounter.status
        )

        finalise_encounter(
            encounter=target,
            suggestions=suggestions,
            queries=queries,
            final_codes=domain_codes
        )

        db.session.add_all(final_codes)
        encounter.status = target.status
        encounter.finalised_at = datetime.now(
            timezone.utc
        ).replace(tzinfo=None)

        db.session.commit()

        return jsonify({"status": encounter.status}), 200

    except FinalisationError as error:
        db.session.rollback()
        return jsonify({"error": str(error)}), 422

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Finalisation failed"}), 500