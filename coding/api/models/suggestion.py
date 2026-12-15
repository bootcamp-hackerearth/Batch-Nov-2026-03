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

    __table_args__ = (
        db.ForeignKeyConstraint(
            ["code_set_id", "code"],
            ["code.code_set_id", "code.code"]
        ),
    )