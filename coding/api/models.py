"""SQLAlchemy models for the eight Sprint 2 entities."""

from .extensions import db
from sqlalchemy import CheckConstraint
from sqlalchemy.dialects.mysql import CHAR, MEDIUMTEXT

# UUID identifiers are stored as CHAR(36) in MySQL. Keep SQLite test schemas
# portable while preserving the production schema's physical type.
UUID = CHAR(36).with_variant(db.String(36), "sqlite")


class CodeSetModel(db.Model):  # type: ignore[name-defined]
    __tablename__ = "code_set"
    code_set_id = db.Column(db.String(32), primary_key=True)
    system = db.Column(db.String(16), nullable=False)
    version = db.Column(db.String(32), nullable=False)
    effective_from = db.Column(db.Date, nullable=False)
    effective_to = db.Column(db.Date, nullable=False)
    __table_args__ = (
        CheckConstraint("system IN ('ICD10CM','ICD10PCS','DRG')"),
        CheckConstraint("effective_from <= effective_to"),
    )
    codes = db.relationship(
        "CodeModel", back_populates="code_set", cascade="all, delete-orphan"
    )

    def to_dict(self):
        return {
            "code_set_id": self.code_set_id,
            "system": self.system,
            "version": self.version,
            "effective_from": self.effective_from.isoformat(),
            "effective_to": self.effective_to.isoformat(),
        }


class CodeModel(db.Model):  # type: ignore[name-defined]
    __tablename__ = "code"
    code_set_id = db.Column(
        db.String(32),
        db.ForeignKey("code_set.code_set_id", ondelete="CASCADE"),
        primary_key=True,
    )
    code = db.Column(db.String(16), primary_key=True)
    description = db.Column(db.String(512), nullable=False)
    billable = db.Column(db.Boolean, nullable=False)
    code_set = db.relationship("CodeSetModel", back_populates="codes")

    def to_dict(self):
        return {
            "code_set_id": self.code_set_id,
            "code": self.code,
            "description": self.description,
            "billable": self.billable,
        }


class EncounterModel(db.Model):  # type: ignore[name-defined]
    __tablename__ = "encounter"
    enc_id = db.Column(UUID, primary_key=True)
    patient_ref = db.Column(db.String(128), nullable=False)
    setting = db.Column(db.String(16), nullable=False)
    admit_date = db.Column(db.Date)
    discharge_date = db.Column(db.Date)
    dos = db.Column(db.Date, nullable=False)
    payer = db.Column(db.String(128), nullable=False)
    status = db.Column(
        db.String(16), nullable=False, default="open", server_default="open"
    )
    __table_args__ = (
        CheckConstraint("setting IN ('inpatient','outpatient')"),
        CheckConstraint(
            "status IN ('open','suggested','queried','coded','final','grouped')"
        ),
    )
    notes = db.relationship(
        "NoteModel", back_populates="encounter", cascade="all, delete-orphan"
    )
    suggestions = db.relationship(
        "SuggestionModel", back_populates="encounter", cascade="all, delete-orphan"
    )
    queries = db.relationship(
        "QueryModel", back_populates="encounter", cascade="all, delete-orphan"
    )
    final_codes = db.relationship(
        "FinalCodeModel", back_populates="encounter", cascade="all, delete-orphan"
    )
    drg_result = db.relationship(
        "DRGResultModel",
        back_populates="encounter",
        cascade="all, delete-orphan",
        uselist=False,
    )

    def to_dict(self):
        return {
            "enc_id": self.enc_id,
            "patient_ref": self.patient_ref,
            "setting": self.setting,
            "admit_date": self.admit_date.isoformat() if self.admit_date else None,
            "discharge_date": (
                self.discharge_date.isoformat() if self.discharge_date else None
            ),
            "dos": self.dos.isoformat(),
            "payer": self.payer,
            "status": self.status,
        }


class NoteModel(db.Model):  # type: ignore[name-defined]
    __tablename__ = "note"
    note_id = db.Column(UUID, primary_key=True)
    enc_id = db.Column(
        UUID, db.ForeignKey("encounter.enc_id", ondelete="CASCADE"), nullable=False
    )
    author_role = db.Column(db.String(16), nullable=False)
    text = db.Column(MEDIUMTEXT().with_variant(db.Text, "sqlite"), nullable=False)
    signed_at = db.Column(db.DateTime, nullable=False)
    __table_args__ = (CheckConstraint("author_role IN ('physician','nurse','other')"),)
    encounter = db.relationship("EncounterModel", back_populates="notes")
    suggestions = db.relationship("SuggestionModel", back_populates="evidence_note")

    def to_dict(self):
        return {
            "note_id": self.note_id,
            "enc_id": self.enc_id,
            "author_role": self.author_role,
            "text": self.text,
            "signed_at": self.signed_at.isoformat(),
        }


class SuggestionModel(db.Model):  # type: ignore[name-defined]
    __tablename__ = "suggestion"
    sugg_id = db.Column(UUID, primary_key=True)
    enc_id = db.Column(
        UUID, db.ForeignKey("encounter.enc_id", ondelete="CASCADE"), nullable=False
    )
    code = db.Column(db.String(16), nullable=False)
    code_set_id = db.Column(
        db.String(32), db.ForeignKey("code_set.code_set_id"), nullable=False
    )
    type = db.Column(db.String(4), nullable=False)
    confidence = db.Column(db.Numeric(4, 3), nullable=False)
    evidence_note_id = db.Column(
        UUID, db.ForeignKey("note.note_id", ondelete="CASCADE"), nullable=False
    )
    evidence_sentence_no = db.Column(db.Integer, nullable=False)
    evidence_text = db.Column(db.Text, nullable=False)
    status = db.Column(
        db.String(16), nullable=False, default="pending", server_default="pending"
    )
    __table_args__ = (
        db.ForeignKeyConstraint(
            ["code_set_id", "code"], ["code.code_set_id", "code.code"]
        ),
        CheckConstraint("type IN ('dx','px')"),
        CheckConstraint("confidence >= 0 AND confidence <= 1"),
        CheckConstraint("evidence_sentence_no >= 1"),
        CheckConstraint("status IN ('pending','accepted','rejected','queried')"),
    )
    encounter = db.relationship("EncounterModel", back_populates="suggestions")
    evidence_note = db.relationship("NoteModel", back_populates="suggestions")

    def to_dict(self):
        return {
            "sugg_id": self.sugg_id,
            "enc_id": self.enc_id,
            "code": self.code,
            "code_set_id": self.code_set_id,
            "type": self.type,
            "confidence": float(self.confidence),
            "evidence_note_id": self.evidence_note_id,
            "evidence_sentence_no": self.evidence_sentence_no,
            "evidence_text": self.evidence_text,
            "status": self.status,
        }


class QueryModel(db.Model):  # type: ignore[name-defined]
    __tablename__ = "query"
    query_id = db.Column(UUID, primary_key=True)
    enc_id = db.Column(
        UUID, db.ForeignKey("encounter.enc_id", ondelete="CASCADE"), nullable=False
    )
    # Automatic queries point to the suggestion that needs clarification.
    # Manually created queries leave this nullable field empty.
    sugg_id = db.Column(
        UUID,
        db.ForeignKey("suggestion.sugg_id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    question = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False)
    response = db.Column(db.Text)
    status = db.Column(
        db.String(16), nullable=False, default="open", server_default="open"
    )
    created_at = db.Column(db.DateTime, nullable=False)
    due_at = db.Column(db.DateTime, nullable=False)
    __table_args__ = (
        CheckConstraint("status IN ('open','answered','escalated','closed')"),
    )
    encounter = db.relationship("EncounterModel", back_populates="queries")

    def to_dict(self):
        return {
            "query_id": self.query_id,
            "enc_id": self.enc_id,
            "sugg_id": self.sugg_id,
            "question": self.question,
            "options": self.options,
            "response": self.response,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "due_at": self.due_at.isoformat(),
        }


class FinalCodeModel(db.Model):  # type: ignore[name-defined]
    __tablename__ = "final_code"
    enc_id = db.Column(
        UUID, db.ForeignKey("encounter.enc_id", ondelete="CASCADE"), primary_key=True
    )
    seq = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(16), nullable=False)
    type = db.Column(db.String(4), nullable=False)
    poa = db.Column(db.String(1))
    __table_args__ = (
        CheckConstraint("seq >= 1"),
        CheckConstraint("type IN ('dx','px')"),
        CheckConstraint("poa IN ('Y','N','U','W') OR poa IS NULL"),
    )
    encounter = db.relationship("EncounterModel", back_populates="final_codes")

    def to_dict(self):
        return {
            "enc_id": self.enc_id,
            "seq": self.seq,
            "code": self.code,
            "type": self.type,
            "poa": self.poa,
        }


class DRGResultModel(db.Model):  # type: ignore[name-defined]
    __tablename__ = "drg_result"
    enc_id = db.Column(
        UUID, db.ForeignKey("encounter.enc_id", ondelete="CASCADE"), primary_key=True
    )
    drg_code = db.Column(db.String(8), nullable=False)
    drg_version = db.Column(db.String(32), nullable=False)
    grouped_at = db.Column(db.DateTime, nullable=False)
    encounter = db.relationship("EncounterModel", back_populates="drg_result")

    def to_dict(self):
        return {
            "enc_id": self.enc_id,
            "drg_code": self.drg_code,
            "drg_version": self.drg_version,
            "grouped_at": self.grouped_at.isoformat(),
        }
