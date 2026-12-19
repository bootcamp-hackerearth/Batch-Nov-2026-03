import uuid
from datetime import datetime, timezone

from coding.api.extensions import db


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class QueryModel(db.Model):
    __tablename__ = "query"

    query_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        nullable=False
    )

    sugg_id = db.Column(
        db.String(36),
        db.ForeignKey("suggestion.sugg_id", name="fk_query_suggestion"),
        nullable=True,
    )

    question = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=True)
    response = db.Column(db.Text, nullable=True)

    status = db.Column(
        db.String(20),
        nullable=False,
        default="open"
    )

    clinician_id = db.Column(db.String(50), nullable=True)
    responded_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now
    )

    due_at = db.Column(db.DateTime, nullable=False)

    encounter = db.relationship("EncounterModel", back_populates="queries")
    suggestion = db.relationship("SuggestionModel", back_populates="queries")

    def to_dict(self):
        return {
            "query_id": self.query_id,
            "enc_id": self.enc_id,
            "sugg_id": self.sugg_id,
            "question": self.question,
            "options": self.options,
            "response": self.response,
            "status": self.status,
            "clinician_id": self.clinician_id,
            "responded_at": self.responded_at.isoformat() if self.responded_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "due_at": self.due_at.isoformat() if self.due_at else None,
        }