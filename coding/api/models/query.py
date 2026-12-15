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

    question = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=True)
    response = db.Column(db.Text, nullable=True)

    status = db.Column(
        db.String(20),
        nullable=False,
        default="open"
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now
    )

    due_at = db.Column(db.DateTime, nullable=False)