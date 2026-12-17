"""SQLAlchemy ORM models matching TDD Section 13 (Complete Entity Specification)."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid
from typing import Any

from extensions import db


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CodeSet(db.Model):
    """Represents a versioned medical code system (e.g. ICD10CM-FY2026)."""

    __tablename__ = "code_set"
    __table_args__ = (
        db.CheckConstraint(
            "`system` IN ('ICD10CM', 'ICD10PCS', 'DRG')",
            name="chk_code_set_system",
        ),
        db.CheckConstraint(
            "effective_from <= effective_to",
            name="chk_code_set_dates",
        ),
    )

    code_set_id = db.Column(db.String(32), primary_key=True)
    system = db.Column(db.String(16), nullable=False)
    version = db.Column(db.String(32), nullable=False)
    effective_from = db.Column(db.Date, nullable=False, index=True)
    effective_to = db.Column(db.Date, nullable=False, index=True)

    codes = db.relationship(
        "Code",
        back_populates="code_set",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    suggestions = db.relationship("Suggestion", back_populates="code_set")

    def to_dict(self) -> dict[str, Any]:
        return {
            "code_set_id": self.code_set_id,
            "system": self.system,
            "version": self.version,
            "effective_from": self.effective_from.isoformat(),
            "effective_to": self.effective_to.isoformat(),
        }


class Code(db.Model):
    """Represents an individual code entry belonging to a CodeSet."""

    __tablename__ = "code"
    __table_args__ = (db.Index("idx_code_value", "code"),)

    code_set_id = db.Column(
        db.String(32),
        db.ForeignKey("code_set.code_set_id", ondelete="CASCADE"),
        primary_key=True,
    )
    code = db.Column(db.String(16), primary_key=True)
    description = db.Column(db.String(512), nullable=False)
    billable = db.Column(db.Boolean, nullable=False, default=True)

    code_set = db.relationship("CodeSet", back_populates="codes")

    def to_dict(self) -> dict[str, Any]:
        return {
            "code_set_id": self.code_set_id,
            "code": self.code,
            "description": self.description,
            "billable": self.billable,
        }


class Encounter(db.Model):
    """Represents an inpatient or outpatient encounter."""

    __tablename__ = "encounter"
    __table_args__ = (
        db.CheckConstraint(
            "setting IN ('inpatient', 'outpatient')",
            name="chk_encounter_setting",
        ),
        db.CheckConstraint(
            "status IN ('open', 'suggested', 'queried', 'coded', 'final', 'grouped')",
            name="chk_encounter_status",
        ),
    )

    enc_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    patient_ref = db.Column(db.String(128), nullable=False, index=True)
    setting = db.Column(db.String(16), nullable=False)
    admit_date = db.Column(db.Date, nullable=True)
    discharge_date = db.Column(db.Date, nullable=True)
    dos = db.Column(db.Date, nullable=False, index=True)
    payer = db.Column(db.String(128), nullable=False)
    status = db.Column(db.String(16), nullable=False, default="open", index=True)

    notes = db.relationship(
        "Note",
        back_populates="encounter",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    suggestions = db.relationship(
        "Suggestion",
        back_populates="encounter",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    queries = db.relationship(
        "Query",
        back_populates="encounter",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    final_codes = db.relationship(
        "FinalCode",
        back_populates="encounter",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="FinalCode.seq",
    )
    drg_result = db.relationship(
        "DRGResult",
        back_populates="encounter",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def to_dict(self) -> dict[str, Any]:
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


class Note(db.Model):
    """Represents a clinical note associated with an encounter."""

    __tablename__ = "note"
    __table_args__ = (
        db.CheckConstraint(
            "author_role IN ('physician', 'nurse', 'other')",
            name="chk_note_author_role",
        ),
    )

    note_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_role = db.Column(db.String(16), nullable=False)
    text = db.Column(db.Text, nullable=False)
    signed_at = db.Column(db.DateTime, nullable=False)

    encounter = db.relationship("Encounter", back_populates="notes")

    def to_dict(self) -> dict[str, Any]:
        return {
            "note_id": self.note_id,
            "enc_id": self.enc_id,
            "author_role": self.author_role,
            "text": self.text,
            "signed_at": self.signed_at.isoformat(),
        }


class Suggestion(db.Model):
    """Represents a candidate code suggestion with sentence-level evidence."""

    __tablename__ = "suggestion"
    __table_args__ = (
        db.ForeignKeyConstraint(
            ["code_set_id", "code"],
            ["code.code_set_id", "code.code"],
            name="fk_suggestion_code",
        ),
        db.CheckConstraint("type IN ('dx', 'px')", name="chk_suggestion_type"),
        db.CheckConstraint(
            "confidence >= 0.000 AND confidence <= 1.000",
            name="chk_suggestion_confidence",
        ),
        db.CheckConstraint(
            "evidence_sentence_no >= 1",
            name="chk_suggestion_sentence_no",
        ),
        db.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', 'queried')",
            name="chk_suggestion_status",
        ),
    )

    sugg_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code = db.Column(db.String(16), nullable=False)
    code_set_id = db.Column(
        db.String(32),
        db.ForeignKey("code_set.code_set_id"),
        nullable=False,
        index=True,
    )
    type = db.Column(db.String(4), nullable=False)
    confidence = db.Column(db.Numeric(4, 3), nullable=False)
    evidence_note_id = db.Column(
        db.String(36),
        db.ForeignKey("note.note_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_sentence_no = db.Column(db.Integer, nullable=False)
    evidence_text = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending", index=True)

    encounter = db.relationship("Encounter", back_populates="suggestions")
    code_set = db.relationship("CodeSet", back_populates="suggestions")
    evidence_note = db.relationship("Note")

    def to_dict(self) -> dict[str, Any]:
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


class Query(db.Model):
    """Represents a clinician documentation query linked to an encounter."""

    __tablename__ = "query"
    __table_args__ = (
        db.CheckConstraint(
            "status IN ('open', 'answered', 'escalated', 'closed')",
            name="chk_query_status",
        ),
    )

    query_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False)
    response = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(16), nullable=False, default="open", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive)
    due_at = db.Column(db.DateTime, nullable=False, index=True)

    encounter = db.relationship("Encounter", back_populates="queries")

    def to_dict(self) -> dict[str, Any]:
        return {
            "query_id": self.query_id,
            "enc_id": self.enc_id,
            "question": self.question,
            "options": self.options,
            "response": self.response,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "due_at": self.due_at.isoformat(),
        }


class FinalCode(db.Model):
    """Represents a sequenced code on the final claim-ready encounter record."""

    __tablename__ = "final_code"
    __table_args__ = (
        db.CheckConstraint("seq >= 1", name="chk_final_code_seq"),
        db.CheckConstraint("type IN ('dx', 'px')", name="chk_final_code_type"),
        db.CheckConstraint(
            "poa IN ('Y', 'N', 'U', 'W') OR poa IS NULL",
            name="chk_final_code_poa",
        ),
    )

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id", ondelete="CASCADE"),
        primary_key=True,
    )
    seq = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(16), nullable=False)
    type = db.Column(db.String(4), nullable=False)
    poa = db.Column(db.String(1), nullable=True)

    encounter = db.relationship("Encounter", back_populates="final_codes")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enc_id": self.enc_id,
            "seq": self.seq,
            "code": self.code,
            "type": self.type,
            "poa": self.poa,
        }


class DRGResult(db.Model):
    """Represents the MS-DRG grouping outcome for a finalised encounter."""

    __tablename__ = "drg_result"

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id", ondelete="CASCADE"),
        primary_key=True,
    )
    drg_code = db.Column(db.String(8), nullable=False)
    drg_version = db.Column(db.String(32), nullable=False)
    grouped_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive)

    encounter = db.relationship("Encounter", back_populates="drg_result")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enc_id": self.enc_id,
            "drg_code": self.drg_code,
            "drg_version": self.drg_version,
            "grouped_at": self.grouped_at.isoformat(),
        }
