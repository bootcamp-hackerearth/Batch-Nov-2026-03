"""Persisted upcoding audit sampling selection records."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from coding.api.extensions import db


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuditSampleModel(db.Model):
    __tablename__ = "audit_sample"

    sample_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id", name="fk_audit_sample_encounter"),
        nullable=False,
    )
    audit_year = db.Column(db.Integer, nullable=True)
    audit_month = db.Column(db.Integer, nullable=True)
    sample_pct = db.Column(db.Numeric(5, 2), nullable=False)
    seed = db.Column(db.Integer, nullable=False)
    initial_drg_code = db.Column(db.String(20), nullable=False)
    final_drg_code = db.Column(db.String(20), nullable=False)
    initial_weight = db.Column(db.Numeric(10, 4), nullable=False)
    final_weight = db.Column(db.Numeric(10, 4), nullable=False)
    selected_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    encounter = db.relationship("EncounterModel", back_populates="audit_samples")

    def to_dict(self):
        return {
            "sample_id": self.sample_id,
            "enc_id": self.enc_id,
            "audit_year": self.audit_year,
            "audit_month": self.audit_month,
            "sample_pct": float(self.sample_pct),
            "seed": self.seed,
            "initial_drg_code": self.initial_drg_code,
            "final_drg_code": self.final_drg_code,
            "initial_weight": float(self.initial_weight),
            "final_weight": float(self.final_weight),
            "selected_at": self.selected_at.isoformat() if self.selected_at else None,
        }
