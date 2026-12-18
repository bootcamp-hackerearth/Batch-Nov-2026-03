from flask import Blueprint, jsonify, request
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone

from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.suggestion import SuggestionModel, QueryModel
from coding.models.final_code import FinalCodeModel
from coding.reference.repository import find_valid_code_by_date
from coding.finalise.checks import VALID_POA


finalisation_bp = Blueprint(
    "finalisation",
    __name__,
    url_prefix="/api/v1"
)


@finalisation_bp.post("/encounters/<enc_id>/finalise")
def finalise_encounter(enc_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON object required"
        }), 400

    codes = data.get("codes")

    if not isinstance(codes, list) or not codes:
        return jsonify({
            "error": "At least one final code is required"
        }), 422

    coder_id = data.get("coder_id")

    if (
        not isinstance(coder_id, str)
        or not coder_id.strip()
        or len(coder_id.strip()) > 100
    ):
        return jsonify({
            "error": "Valid coder_id is required"
        }), 422

    coder_id = coder_id.strip()

    try:

        # 1. Retrieve and lock the encounter

        encounter = db.session.execute(
            db.select(EncounterModel)
            .where(EncounterModel.enc_id == enc_id)
            .with_for_update()
        ).scalar_one_or_none()

        if encounter is None:
            return jsonify({
                "error": "Encounter not found"
            }), 404

        if encounter.status == "final":
            return jsonify({
                "error": "Encounter is already finalised"
            }), 409

        # 2. Check unresolved clinical queries

        unresolved_query = db.session.execute(
            db.select(QueryModel.query_id)
            .where(
                QueryModel.enc_id == enc_id,
                QueryModel.status.in_(["open", "escalated"])
            )
        ).first()

        if unresolved_query:
            return jsonify({
                "error": "Encounter has unresolved clinical queries"
            }), 422

        # 3. Check unresolved suggestions

        unresolved_suggestion = db.session.execute(
            db.select(SuggestionModel.sugg_id)
            .where(
                SuggestionModel.enc_id == enc_id,
                SuggestionModel.status.in_(["pending", "queried"])
            )
        ).first()

        if unresolved_suggestion:
            return jsonify({
                "error": "Encounter has suggestions awaiting coder review"
            }), 422

        # 4. Determine applicable reference date

        reference_date = (
            encounter.discharge_date
            if encounter.setting == "inpatient"
            else encounter.dos
        )

        if reference_date is None:
            return jsonify({
                "error": "Applicable reference date is missing"
            }), 422

        # 5. Validate final codes

        validated_codes = []
        seen_codes = set()

        for seq, item in enumerate(codes, start=1):

            if not isinstance(item, dict):
                return jsonify({
                    "error": f"Invalid code entry at sequence {seq}"
                }), 422

            code = item.get("code")
            code_type = item.get("type")
            poa = item.get("poa")

            if not isinstance(code, str) or not code.strip():
                return jsonify({
                    "error": f"Code is required at sequence {seq}"
                }), 422

            if code_type not in ("dx", "px"):
                return jsonify({
                    "error": "Code type must be dx or px"
                }), 422

            normalized_code = (
                code.strip().replace(".", "").upper()
            )

            # Principal diagnosis must be first

            if seq == 1 and code_type != "dx":
                return jsonify({
                    "error": "Principal diagnosis must be at sequence 1"
                }), 422

            # Prevent duplicate medical codes

            code_key = (normalized_code, code_type)

            if code_key in seen_codes:
                return jsonify({
                    "error": f"Duplicate final code: {normalized_code}"
                }), 422

            seen_codes.add(code_key)

            # Validate POA indicator

            if poa is not None:

                if not isinstance(poa, str):
                    return jsonify({
                        "error": "POA must be a valid string"
                    }), 422

                poa = poa.strip().upper()

                if poa not in VALID_POA:
                    return jsonify({
                        "error": "POA must be Y, N, U or W"
                    }), 422

            if code_type == "px" and poa is not None:
                return jsonify({
                    "error": "Procedure codes must not have a POA indicator"
                }), 422

            if (
                encounter.setting == "inpatient"
                and code_type == "dx"
                and poa is None
            ):
                return jsonify({
                    "error": (
                        f"Inpatient diagnosis {normalized_code} "
                        "requires a valid POA indicator"
                    )
                }), 422

            # Validate code against reference database

            reference_code = find_valid_code_by_date(
                normalized_code,
                code_type,
                reference_date
            )

            if reference_code is None:
                return jsonify({
                    "error": (
                        f"Code {normalized_code} is not valid "
                        f"for date {reference_date}"
                    )
                }), 422

            validated_codes.append(
                FinalCodeModel(
                    enc_id=enc_id,
                    seq=seq,
                    code=reference_code.code,
                    code_set_id=reference_code.code_set_id,
                    type=code_type,
                    poa=poa
                )
            )

        # 6. Save validated final codes

        db.session.add_all(validated_codes)

        # 7. Close answered clinical queries

        answered_queries = db.session.execute(
            db.select(QueryModel).where(
                QueryModel.enc_id == enc_id,
                QueryModel.status == "answered"
            )
        ).scalars().all()

        for query in answered_queries:
            query.status = "closed"

        # 8. Mark encounter as final

        encounter.status = "final"
        encounter.finalised_by = coder_id
        encounter.finalised_at = datetime.now(
            timezone.utc
        ).replace(tzinfo=None)

        db.session.commit()

        return jsonify({
            "status": "final"
        }), 200

    except SQLAlchemyError:

        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500
