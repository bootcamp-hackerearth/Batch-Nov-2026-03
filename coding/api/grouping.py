from flask import Blueprint, jsonify
from extensions import db
from coding.models import Encounter, FinalCode, DRGResult
from coding.finalise.checks import FinalCode as DomainFinalCode
from coding.grouping.drg import (
    group_final_codes,
    DRGGroupingError
)


grouping_bp = Blueprint(
    "grouping",
    __name__,
    url_prefix="/api/v1"
)


@grouping_bp.post("/encounters/<enc_id>/group")
def group(enc_id):
    encounter = db.session.get(Encounter, enc_id)

    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if encounter.status != "final":
        return jsonify({
            "error": "Encounter must be finalised before grouping"
        }), 422

    if encounter.setting != "inpatient":
        return jsonify({
            "error": "DRG grouping requires an inpatient encounter"
        }), 422

    if encounter.discharge_date is None:
        return jsonify({
            "error": "Discharge date is required"
        }), 422

    existing = db.session.get(DRGResult, enc_id)

    if existing is not None:
        return jsonify({
            "drg_code": existing.drg_code,
            "drg_version": existing.drg_version
        }), 200

    try:
        codes = FinalCode.query.filter_by(
            enc_id=enc_id
        ).order_by(FinalCode.seq).all()

        domain_codes = [
            DomainFinalCode(
                encounter_id=enc_id,
                code=item.code,
                code_type=(
                    "ICD-10-CM" if item.type == "dx"
                    else "ICD-10-PCS"
                ),
                seq=item.seq,
                poa=item.poa,
                is_principal=(
                    item.type == "dx" and item.seq == 1
                )
            )
            for item in codes
        ]

        result = group_final_codes(
            enc_id=enc_id,
            status=encounter.status,
            discharge_date=encounter.discharge_date,
            patient_type=encounter.setting,
            final_codes=domain_codes
        )

        drg_result = DRGResult(
            enc_id=enc_id,
            drg_code=result.drg_code,
            drg_version=result.drg_version,
            grouped_at=result.grouped_at.replace(tzinfo=None)
        )

        db.session.add(drg_result)
        db.session.commit()

        return jsonify({
            "drg_code": drg_result.drg_code,
            "drg_version": drg_result.drg_version
        }), 200

    except DRGGroupingError as error:
        db.session.rollback()
        return jsonify({"error": str(error)}), 422

    except Exception:
        db.session.rollback()
        return jsonify({"error": "DRG grouping failed"}), 500
    