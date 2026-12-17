
from datetime import datetime, timezone

from coding.extensions import db


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuditRecordModel(db.Model):

    __tablename__ = "audit_record"

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        primary_key=True
    )

    drg_code_set_id = db.Column(
        db.String(64),
        db.ForeignKey("drg_code_set.drg_code_set_id"),
        nullable=True
    )

    initial_drg_code = db.Column(
        db.String(3),
        nullable=True
    )

    final_drg_code = db.Column(
        db.String(3),
        nullable=True
    )

    initial_weight = db.Column(
        db.Numeric(10, 4),
        nullable=True
    )

    final_weight = db.Column(
        db.Numeric(10, 4),
        nullable=True
    )

    weight_delta = db.Column(
        db.Numeric(11, 4),
        nullable=True
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="pending"
    )

    reason = db.Column(
        db.Text,
        nullable=True
    )

    initial_calculated_at = db.Column(
        db.DateTime,
        nullable=True
    )

    evaluated_at = db.Column(
        db.DateTime,
        nullable=True
    )

    selected_for_audit = db.Column(
        db.Boolean,
        nullable=False,
        default=False
    )

    selected_at = db.Column(
        db.DateTime,
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now
    )

    reviewer_id = db.Column(
        db.String(100),
        nullable=True
    )

    review_outcome = db.Column(
        db.String(20),
        nullable=True
    )

    review_notes = db.Column(
        db.Text,
        nullable=True
    )

    reviewed_at = db.Column(
        db.DateTime,
        nullable=True
    )

    encounter = db.relationship("EncounterModel")

    __table_args__ = (
        db.ForeignKeyConstraint(
            ["drg_code_set_id", "initial_drg_code"],
            ["drg_code.drg_code_set_id", "drg_code.drg_code"],
            name="fk_audit_initial_drg"
        ),
        db.ForeignKeyConstraint(
            ["drg_code_set_id", "final_drg_code"],
            ["drg_code.drg_code_set_id", "drg_code.drg_code"],
            name="fk_audit_final_drg"
        ),
        db.CheckConstraint(
            "status IN ('pending', 'eligible', "
            "'not_eligible', 'unassessable')",
            name="ck_audit_status"
        ),
        db.CheckConstraint(
            "initial_weight IS NULL OR initial_weight >= 0",
            name="ck_audit_initial_weight"
        ),
        db.CheckConstraint(
            "final_weight IS NULL OR final_weight >= 0",
            name="ck_audit_final_weight"
        ),
        db.CheckConstraint(
            "selected_for_audit = 0 OR status = 'eligible'",
            name="ck_audit_selection"
        ),
        db.CheckConstraint(
            "review_outcome IS NULL OR "
            "review_outcome IN ('confirmed', 'discrepancy')",
            name="ck_audit_review_outcome"
        ),
        db.CheckConstraint(
            "(reviewer_id IS NULL AND review_outcome IS NULL "
            "AND reviewed_at IS NULL AND review_notes IS NULL) "
            "OR (reviewer_id IS NOT NULL "
            "AND review_outcome IS NOT NULL "
            "AND reviewed_at IS NOT NULL "
            "AND selected_for_audit = 1)",
            name="ck_audit_review_consistency"
        ),
        db.Index(
            "ix_audit_status_selected",
            "status",
            "selected_for_audit"
        ),
    )

class AuditRunModel(db.Model):

    __tablename__ = "audit_run"

    year = db.Column(
        db.Integer,
        primary_key=True
    )

    month = db.Column(
        db.Integer,
        primary_key=True
    )

    eligible_count = db.Column(
        db.Integer,
        nullable=False
    )

    selected_count = db.Column(
        db.Integer,
        nullable=False
    )

    sample_pct = db.Column(
        db.Numeric(5, 2),
        nullable=False
    )

    random_seed = db.Column(
        db.Integer,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now
    )

    __table_args__ = (
        db.CheckConstraint(
            "year BETWEEN 1 AND 9999",
            name="ck_audit_run_year"
        ),
        db.CheckConstraint(
            "month BETWEEN 1 AND 12",
            name="ck_audit_run_month"
        ),
        db.CheckConstraint(
            "eligible_count >= 0",
            name="ck_audit_run_eligible_count"
        ),
        db.CheckConstraint(
            "selected_count >= 0 AND "
            "selected_count <= eligible_count",
            name="ck_audit_run_selected_count"
        ),
        db.CheckConstraint(
            "sample_pct BETWEEN 0 AND 100",
            name="ck_audit_run_percentage"
        ),
    )
