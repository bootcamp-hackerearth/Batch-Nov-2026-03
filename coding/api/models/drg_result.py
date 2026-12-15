from datetime import datetime, timezone

from coding.api.extensions import db


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class DRGResultModel(db.Model):
    __tablename__ = "drg_result"

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        primary_key=True
    )

    drg_code = db.Column(db.String(20), nullable=False)
    drg_version = db.Column(db.String(30), nullable=False)

    grouped_at = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now
    )