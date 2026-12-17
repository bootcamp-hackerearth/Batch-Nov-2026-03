
from uuid import uuid4

from coding.extensions import db


class EncounterModel(db.Model):
    __tablename__ = "encounter"

    enc_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )

    patient_ref = db.Column(
        db.String(100), nullable=False
    )

    setting = db.Column(
        db.String(20), nullable=False
    )

    admit_date = db.Column(db.Date)
    discharge_date = db.Column(db.Date)
    dos = db.Column(db.Date)

    finalised_at = db.Column(
        db.DateTime,
        nullable=True,
        index=True
    )

    finalised_by = db.Column(
        db.String(100),
        nullable=True
    )

    payer = db.Column(
        db.String(100), nullable=False
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="open"
    )

    notes = db.relationship(
        "NoteModel",
        back_populates="encounter",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.CheckConstraint(
            "setting IN ('inpatient', 'outpatient')",
            name="ck_encounter_setting"
        ),
        db.CheckConstraint(
            "status IN ('open', 'suggested', 'queried', 'coded', 'final')",
            name="ck_encounter_status"
        ),
        db.CheckConstraint(
            "discharge_date IS NULL OR admit_date IS NULL "
            "OR discharge_date >= admit_date",
            name="ck_encounter_dates"
        ),
        db.Index("ix_encounter_status", "status"),
    )


class NoteModel(db.Model):
    __tablename__ = "note"

    note_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        nullable=False,
        index=True
    )

    author_role = db.Column(
        db.String(20), nullable=False
    )

    text = db.Column(
        db.Text, nullable=False
    )

    signed_at = db.Column(
        db.DateTime, nullable=False
    )

    encounter = db.relationship(
        "EncounterModel",
        back_populates="notes"
    )

    __table_args__ = (
        db.CheckConstraint(
            "author_role IN ('physician', 'nurse', 'other')",
            name="ck_note_author_role"
        ),
    )
