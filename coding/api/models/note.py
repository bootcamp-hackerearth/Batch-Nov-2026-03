import uuid

from coding.api.extensions import db


class NoteModel(db.Model):
    __tablename__ = "note"

    note_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        nullable=False
    )

    author_role = db.Column(db.String(20), nullable=False)
    text = db.Column(db.Text, nullable=False)
    signed_at = db.Column(db.DateTime, nullable=True)

    encounter = db.relationship("EncounterModel", back_populates="notes")
    suggestions = db.relationship("SuggestionModel", back_populates="evidence_note")

    def to_dict(self):
        return {
            "note_id": self.note_id,
            "enc_id": self.enc_id,
            "author_role": self.author_role,
            "text": self.text,
            "signed_at": self.signed_at.isoformat() if self.signed_at else None,
        }