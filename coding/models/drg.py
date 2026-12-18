from datetime import datetime, timezone

from coding.extensions import db


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class DRGCodeSetModel(db.Model):

    __tablename__ = "drg_code_set"

    drg_code_set_id = db.Column(
        db.String(64),
        primary_key=True
    )

    version = db.Column(
        db.String(32),
        nullable=False
    )

    effective_from = db.Column(
        db.Date,
        nullable=False
    )

    effective_to = db.Column(
        db.Date,
        nullable=False
    )

    source_file = db.Column(
        db.String(255),
        nullable=False
    )

    codes = db.relationship(
        "DRGCodeModel",
        back_populates="code_set"
    )

    __table_args__ = (
        db.CheckConstraint(
            "effective_to >= effective_from",
            name="ck_drg_code_set_dates"
        ),
        db.Index(
            "ix_drg_code_set_dates",
            "effective_from",
            "effective_to"
        ),
    )


class DRGCodeModel(db.Model):

    __tablename__ = "drg_code"

    drg_code_set_id = db.Column(
        db.String(64),
        db.ForeignKey("drg_code_set.drg_code_set_id"),
        primary_key=True
    )

    drg_code = db.Column(
        db.String(3),
        primary_key=True
    )

    description = db.Column(
        db.Text,
        nullable=False
    )

    mdc = db.Column(
        db.String(10),
        nullable=True
    )

    drg_type = db.Column(
        db.String(10),
        nullable=True
    )

    relative_weight = db.Column(
        db.Numeric(10, 4),
        nullable=True
    )

    code_set = db.relationship(
        "DRGCodeSetModel",
        back_populates="codes"
    )

    __table_args__ = (
        db.CheckConstraint(
            "relative_weight IS NULL OR relative_weight >= 0",
            name="ck_drg_relative_weight"
        ),
    )


class DRGRuleModel(db.Model):

    __tablename__ = "drg_rule"

    drg_code_set_id = db.Column(
        db.String(64),
        primary_key=True
    )

    diagnosis_code = db.Column(
        db.String(20),
        primary_key=True
    )

    procedure_code = db.Column(
        db.String(20),
        primary_key=True
    )

    drg_code = db.Column(
        db.String(3),
        nullable=False
    )

    __table_args__ = (
        db.ForeignKeyConstraint(
            ["drg_code_set_id", "drg_code"],
            ["drg_code.drg_code_set_id", "drg_code.drg_code"],
            name="fk_drg_rule_reference"
        ),
    )


class DRGResultModel(db.Model):

    __tablename__ = "drg_result"

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        primary_key=True
    )

    drg_code_set_id = db.Column(
        db.String(64),
        nullable=False
    )

    drg_code = db.Column(
        db.String(3),
        nullable=False
    )

    drg_version = db.Column(
        db.String(32),
        nullable=False
    )

    grouped_at = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now
    )

    encounter = db.relationship("EncounterModel")

    __table_args__ = (
        db.ForeignKeyConstraint(
            ["drg_code_set_id", "drg_code"],
            ["drg_code.drg_code_set_id", "drg_code.drg_code"],
            name="fk_drg_result_reference"
        ),
        db.Index(
            "ix_drg_result_grouped_at",
            "grouped_at"
        ),
    )