"""Upcoding audit eligibility and random sampling API endpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from config import AUDIT_SAMPLE_PCT, RANDOM_SEED
from coding.api.extensions import db
from coding.api.models.audit_sample import AuditSampleModel
from coding.api.models.encounter import EncounterModel
from coding.api.services.audit_service import (
    evaluate_encounter_audit,
    list_eligible_audit_encounters,
    run_audit_sampling,
)

audit_bp = Blueprint("audit", __name__)


def _parse_optional_int(raw: object, name: str) -> int | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, bool):
        raise ValueError(f"'{name}' must be an integer.")
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'{name}' must be an integer.") from exc


@audit_bp.route("/api/v1/encounters/<string:enc_id>/audit", methods=["GET", "POST"])
def encounter_audit_eligibility(enc_id: str):
    """Evaluate upcoding audit eligibility (final_weight > initial_weight) for an encounter."""
    encounter = db.session.get(EncounterModel, enc_id)
    if encounter is None:
        return jsonify({"error": "Encounter not found"}), 404

    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify({"error": "Request body must be a JSON object"}), 400
        initial_drg_code = data.get("initial_drg_code")
        persist_initial = bool(data.get("save", True))
    else:
        initial_drg_code = request.args.get("initial_drg_code")
        persist_initial = request.args.get("save", "false").strip().lower() == "true"

    try:
        result = evaluate_encounter_audit(
            encounter=encounter,
            initial_drg_code=initial_drg_code,
            persist_initial=persist_initial,
        )
        if persist_initial:
            db.session.commit()
        return jsonify(result), 200

    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 422

    except Exception as exc:
        db.session.rollback()
        return jsonify({"error": "Failed to evaluate audit eligibility", "details": str(exc)}), 500


@audit_bp.route("/api/v1/audit/eligible", methods=["GET"])
def get_eligible_audit():
    """List all grouped encounters eligible for upcoding audit (optionally filtered by year & month)."""
    try:
        year = _parse_optional_int(request.args.get("year"), "year")
        month = _parse_optional_int(request.args.get("month"), "month")
        result = list_eligible_audit_encounters(year=year, month=month)
        return jsonify(result), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 422


@audit_bp.route("/api/v1/audit/sample", methods=["POST"])
def create_audit_sample():
    """Run reproducible random audit sampling over eligible grouped encounters."""
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    raw_pct = data.get("sample_pct", float(AUDIT_SAMPLE_PCT))
    raw_seed = data.get("seed", RANDOM_SEED)
    persist = data.get("persist", True)

    if isinstance(raw_pct, bool) or not isinstance(raw_pct, (int, float)):
        return jsonify({"error": "'sample_pct' must be a number between 0 and 100."}), 422
    if not isinstance(persist, bool):
        return jsonify({"error": "'persist' must be a boolean."}), 422

    try:
        seed = _parse_optional_int(raw_seed, "seed")
        year = _parse_optional_int(data.get("year"), "year")
        month = _parse_optional_int(data.get("month"), "month")

        result = run_audit_sampling(
            sample_pct=float(raw_pct),
            seed=seed if seed is not None else RANDOM_SEED,
            year=year,
            month=month,
            persist=persist,
        )
        if persist:
            db.session.commit()

        return jsonify(result), 201 if persist else 200

    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 422

    except Exception as exc:
        db.session.rollback()
        return jsonify({"error": "Failed to generate audit sample", "details": str(exc)}), 500


@audit_bp.route("/api/v1/audit/samples", methods=["GET"])
def list_audit_samples():
    """Retrieve persisted upcoding audit sample records."""
    try:
        year = _parse_optional_int(request.args.get("year"), "year")
        month = _parse_optional_int(request.args.get("month"), "month")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 422

    enc_id = request.args.get("enc_id")

    query = db.session.query(AuditSampleModel)
    if year is not None:
        query = query.filter(AuditSampleModel.audit_year == year)
    if month is not None:
        query = query.filter(AuditSampleModel.audit_month == month)
    if enc_id:
        query = query.filter(AuditSampleModel.enc_id == enc_id.strip())

    rows = query.order_by(AuditSampleModel.selected_at.desc()).all()
    return jsonify(
        {
            "count": len(rows),
            "samples": [row.to_dict() for row in rows],
        }
    ), 200
