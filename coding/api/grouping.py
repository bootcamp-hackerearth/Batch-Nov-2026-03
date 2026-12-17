
from flask import Blueprint, jsonify
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from coding.extensions import db
from coding.audit.service import evaluate_final_drg

from coding.models.encounter import EncounterModel
from coding.models.final_code import FinalCodeModel
from coding.models.drg import DRGResultModel

from coding.reference.drg_repository import (
    lookup_drg_from_db,
    DRGLookupError,
)


grouping_bp = Blueprint(
    "grouping",
    __name__,
    url_prefix="/api/v1"
)


@grouping_bp.route(
    "/encounters/<enc_id>/group",
    methods=["POST"]
)
def group_encounter(enc_id):

    try:

        encounter = db.session.execute(
            select(EncounterModel)
            .where(EncounterModel.enc_id == enc_id)
            .with_for_update()
        ).scalar_one_or_none()

        if encounter is None:
            return jsonify({
                "error": "Encounter not found."
            }), 404

        if encounter.status != "final":
            return jsonify({
                "error": "Encounter must be finalised before grouping."
            }), 422

        if encounter.setting != "inpatient":
            return jsonify({
                "error": "DRG grouping requires an inpatient encounter."
            }), 422

        if encounter.discharge_date is None:
            return jsonify({
                "error": "Discharge date is required for DRG grouping."
            }), 422

        existing_result = db.session.get(
            DRGResultModel,
            enc_id
        )

        if existing_result is not None:

            return jsonify({
                "drg_code": existing_result.drg_code,
                "drg_version": existing_result.drg_version
            }), 200

        final_codes = db.session.execute(
            select(FinalCodeModel)
            .where(FinalCodeModel.enc_id == enc_id)
            .order_by(FinalCodeModel.seq)
        ).scalars().all()

        principal_diagnoses = [
            item for item in final_codes
            if item.type == "dx" and item.seq == 1
        ]

        procedures = [
            item for item in final_codes
            if item.type == "px"
        ]

        if len(principal_diagnoses) != 1:
            return jsonify({
                "error": "Exactly one principal diagnosis is required."
            }), 422

        if len(procedures) != 1:
            return jsonify({
                "error": (
                    "The current grouping rules require "
                    "exactly one procedure code."
                )
            }), 422

        secondary_diagnoses = [
            item for item in final_codes
            if item.type == "dx" and item.seq != 1
        ]

        if secondary_diagnoses:
            return jsonify({
                "error": (
                    "Grouping with secondary diagnoses "
                    "is not supported by the current rules."
                )
            }), 422

        grouping_result = lookup_drg_from_db(
            diagnosis_code=principal_diagnoses[0].code,
            procedure_code=procedures[0].code,
            discharge_date=encounter.discharge_date
        )

        result = DRGResultModel(
            enc_id=enc_id,
            drg_code_set_id=grouping_result["drg_code_set_id"],
            drg_code=grouping_result["drg_code"],
            drg_version=grouping_result["drg_version"]
        )

        db.session.add(result)

        evaluate_final_drg(
            encounter,
            grouping_result
        )

        response = {
            "drg_code": grouping_result["drg_code"],
            "drg_version": grouping_result["drg_version"]
        }

        db.session.commit()

        return jsonify(response), 200

    except DRGLookupError as error:

        db.session.rollback()

        return jsonify({
            "error": str(error)
        }), 422

    except SQLAlchemyError:

        db.session.rollback()

        return jsonify({
            "error": "Database error during DRG grouping."
        }), 500
