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