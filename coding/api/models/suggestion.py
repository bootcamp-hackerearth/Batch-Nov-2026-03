import uuid

from coding.api.extensions import db


class SuggestionModel(db.Model):
    __tablename__ = "suggestion"

    sugg_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        nullable=False
    )

    code = db.Column(db.String(20), nullable=False)
    code_set_id = db.Column(db.String(50), nullable=False)

    type = db.Column(db.String(2), nullable=False)

    confidence = db.Column(db.Numeric(4, 3), nullable=False)

    evidence_note_id = db.Column(
        db.String(36),
        db.ForeignKey("note.note_id"),
        nullable=True
    )

    evidence_sentence_no = db.Column(db.Integer, nullable=False)
    evidence_text = db.Column(db.Text, nullable=False)

    status = db.Column(
        db.String(20),
        nullable=False,
        default="pending"
    )

    coder_id = db.Column(db.String(50), nullable=True)
    decided_at = db.Column(db.DateTime, nullable=True)

    __table_args__ = (
        db.ForeignKeyConstraint(
            ["code_set_id", "code"],
            ["code.code_set_id", "code.code"]
        ),
    )

    encounter = db.relationship("EncounterModel", back_populates="suggestions")
    evidence_note = db.relationship("NoteModel", back_populates="suggestions")
    code_ref = db.relationship(
        "CodeModel",
        foreign_keys="[SuggestionModel.code_set_id, SuggestionModel.code]",
        primaryjoin=(
            "and_(SuggestionModel.code_set_id == CodeModel.code_set_id, "
            "SuggestionModel.code == CodeModel.code)"
        ),
        viewonly=True,
    )
    queries = db.relationship("QueryModel", back_populates="suggestion")

    def to_dict(self):
        return {
            "sugg_id": self.sugg_id,
            "enc_id": self.enc_id,
            "code": self.code,
            "code_set_id": self.code_set_id,
            "type": self.type,
            "description": self.code_ref.description if self.code_ref else None,
            "confidence": float(self.confidence),
            "evidence_note_id": self.evidence_note_id,
            "evidence_sentence_no": self.evidence_sentence_no,
            "evidence_text": self.evidence_text,
            "status": self.status,
            "query_id": self.queries[0].query_id if self.queries else None,
            "coder_id": self.coder_id,
            "decided_at": self.decided_at.isoformat() if self.decided_at else None,
        }
