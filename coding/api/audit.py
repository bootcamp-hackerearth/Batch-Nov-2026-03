from datetime import datetime, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.audit import AuditRecordModel
from coding.audit.monthly import (
    run_monthly_audit,
    AuditSamplingError,
)


audit_bp = Blueprint(
    "audit",
    __name__,
    url_prefix="/api/v1"
)


@audit_bp.post("/audit/sample")
def generate_audit_sample():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON object required"
        }), 400

    try:

        run = run_monthly_audit(
            data.get("year"),
            data.get("month")
        )

        result = {
            "year": run.year,
            "month": run.month,
            "eligible_count": run.eligible_count,
            "selected_count": run.selected_count,
            "sample_pct": float(run.sample_pct)
        }

        db.session.commit()

        return jsonify(result), 200

    except AuditSamplingError as error:

        db.session.rollback()

        return jsonify({
            "error": str(error)
        }), 422

    except SQLAlchemyError:

        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500


@audit_bp.get("/audit/worklist")
def audit_worklist():

    status = request.args.get("status", "pending")

    if status not in ("pending", "reviewed", "all"):
        return jsonify({
            "error": "Invalid audit worklist status"
        }), 422

    try:

        statement = (
            db.select(AuditRecordModel)
            .where(
                AuditRecordModel.selected_for_audit.is_(True)
            )
        )

        if status == "pending":
            statement = statement.where(
                AuditRecordModel.reviewed_at.is_(None)
            )

        elif status == "reviewed":
            statement = statement.where(
                AuditRecordModel.reviewed_at.is_not(None)
            )

        records = db.session.execute(
            statement.order_by(
                AuditRecordModel.selected_at,
                AuditRecordModel.enc_id
            )
        ).scalars().all()

        result = []

        for record in records:

            result.append({
                "enc_id": record.enc_id,
                "initial_drg": record.initial_drg_code,
                "final_drg": record.final_drg_code,
                "initial_weight": float(record.initial_weight),
                "final_weight": float(record.final_weight),
                "weight_delta": float(record.weight_delta),
                "finalised_by": record.encounter.finalised_by,
                "reviewer_id": record.reviewer_id,
                "review_outcome": record.review_outcome,
                "review_notes": record.review_notes,
                "reviewed_at": (
                    record.reviewed_at.isoformat() + "Z"
                    if record.reviewed_at else None
                )
            })

        return jsonify(result), 200

    except SQLAlchemyError:

        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500


@audit_bp.post("/audit/<enc_id>/review")
def review_audit(enc_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON object required"
        }), 400

    reviewer_id = data.get("reviewer_id")
    outcome = data.get("outcome")
    notes = data.get("notes")

    if (
        not isinstance(reviewer_id, str)
        or not reviewer_id.strip()
        or len(reviewer_id.strip()) > 100
    ):
        return jsonify({
            "error": "Valid reviewer_id is required"
        }), 422

    reviewer_id = reviewer_id.strip()

    if outcome not in ("confirmed", "discrepancy"):
        return jsonify({
            "error": "Invalid review outcome"
        }), 422

    if (
        not isinstance(notes, str)
        or not notes.strip()
        or len(notes.strip()) > 2000
    ):
        return jsonify({
            "error": "Review notes must contain 1 to 2000 characters"
        }), 422

    try:

        encounter = db.session.execute(
            db.select(EncounterModel)
            .where(EncounterModel.enc_id == enc_id)
            .with_for_update()
        ).scalar_one_or_none()

        if encounter is None:
            return jsonify({
                "error": "Encounter not found"
            }), 404

        audit = db.session.execute(
            db.select(AuditRecordModel)
            .where(AuditRecordModel.enc_id == enc_id)
            .with_for_update()
        ).scalar_one_or_none()

        if audit is None:
            return jsonify({
                "error": "Audit record not found"
            }), 404

        if (
            encounter.status != "final"
            or audit.status != "eligible"
            or not audit.selected_for_audit
        ):
            return jsonify({
                "error": "Encounter is not selected for audit review"
            }), 422

        if audit.reviewed_at is not None:
            return jsonify({
                "error": "Audit review already completed"
            }), 409

        if not encounter.finalised_by:
            return jsonify({
                "error": "Original finalising coder is unavailable"
            }), 422

        if (
            reviewer_id.casefold()
            == encounter.finalised_by.strip().casefold()
        ):
            return jsonify({
                "error": "Original coder cannot review their own encounter"
            }), 422

        audit.reviewer_id = reviewer_id
        audit.review_outcome = outcome
        audit.review_notes = notes.strip()

        audit.reviewed_at = datetime.now(
            timezone.utc
        ).replace(tzinfo=None)

        result = {
            "enc_id": enc_id,
            "status": "reviewed",
            "reviewer_id": reviewer_id,
            "outcome": outcome,
            "reviewed_at": (
                audit.reviewed_at.isoformat() + "Z"
            )
        }

        db.session.commit()

        return jsonify(result), 200

    except SQLAlchemyError:

        db.session.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500
