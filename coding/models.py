from datetime import datetime, timezone
from uuid import uuid4
from extensions import db


class CodeSet(db.Model):
    __tablename__ = "code_set"

    code_set_id = db.Column(db.String(64), primary_key=True)
    system = db.Column(db.String(20), nullable=False)
    version = db.Column(db.String(50), nullable=False)
    effective_from = db.Column(db.Date, nullable=False)
    effective_to = db.Column(db.Date)


class Code(db.Model):
    __tablename__ = "code"

    code_set_id = db.Column(
        db.String(64),
        db.ForeignKey("code_set.code_set_id"),
        primary_key=True
    )
    code = db.Column(db.String(32), primary_key=True)
    description = db.Column(db.Text, nullable=False)
    billable = db.Column(db.Boolean, nullable=False)


class Encounter(db.Model):
    __tablename__ = "encounter"

    enc_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )
    patient_ref = db.Column(db.String(100), nullable=False)
    setting = db.Column(db.String(20), nullable=False)
    admit_date = db.Column(db.Date)
    discharge_date = db.Column(db.Date)
    dos = db.Column(db.Date)
    payer = db.Column(db.String(100))
    status = db.Column(db.String(20), default="open", nullable=False)
    initial_drg_code = db.Column(db.String(10), nullable=True)
    finalised_at = db.Column(db.DateTime, nullable=True)


class Note(db.Model):
    __tablename__ = "note"

    note_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )
    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        nullable=False
    )
    author_role = db.Column(db.String(20), nullable=False)
    text = db.Column(db.Text, nullable=False)
    signed_at = db.Column(db.DateTime, nullable=False)


class Suggestion(db.Model):
    __tablename__ = "suggestion"

    sugg_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )
    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        nullable=False
    )
    code = db.Column(db.String(32), nullable=False)
    code_set_id = db.Column(
        db.String(64),
        db.ForeignKey("code_set.code_set_id"),
        nullable=False
    )
    type = db.Column(db.String(10), nullable=False)
    confidence = db.Column(db.Numeric(4, 3), nullable=False)
    evidence_note_id = db.Column(
        db.String(36),
        db.ForeignKey("note.note_id"),
        nullable=False
    )
    evidence_sentence_no = db.Column(db.Integer, nullable=False)
    evidence_text = db.Column(db.Text, nullable=False)
    status = db.Column(
        db.String(20),
        default="pending",
        nullable=False
    )


class Query(db.Model):
    __tablename__ = "query"

    query_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )
    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        nullable=False
    )
    question = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False)
    response = db.Column(db.Text)
    status = db.Column(db.String(20), default="open", nullable=False)
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False
    )
    escalated_at = db.Column(db.DateTime, nullable=True)
    due_at = db.Column(db.DateTime, nullable=False)


class FinalCode(db.Model):
    __tablename__ = "final_code"

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        primary_key=True
    )
    seq = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(32), nullable=False)
    type = db.Column(db.String(10), nullable=False)
    poa = db.Column(db.String(1))


class DRGResult(db.Model):
    __tablename__ = "drg_result"

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        primary_key=True
    )
    drg_code = db.Column(db.String(10), nullable=False)
    drg_version = db.Column(db.String(50), nullable=False)
    grouped_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False
    )