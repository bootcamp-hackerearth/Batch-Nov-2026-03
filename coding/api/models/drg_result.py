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

    initial_drg_code = db.Column(db.String(20), nullable=True)
    initial_weight = db.Column(db.Numeric(10, 4), nullable=True)
    final_weight = db.Column(db.Numeric(10, 4), nullable=True)
    eligible_for_audit = db.Column(db.Boolean, nullable=True)
    finalised_date = db.Column(db.Date, nullable=True)

    encounter = db.relationship("EncounterModel", back_populates="drg_result")

    def to_dict(self):
        return {
            "enc_id": self.enc_id,
            "drg_code": self.drg_code,
            "drg_version": self.drg_version,
            "grouped_at": self.grouped_at.isoformat() if self.grouped_at else None,
            "initial_drg_code": self.initial_drg_code,
            "initial_weight": float(self.initial_weight) if self.initial_weight is not None else None,
            "final_weight": float(self.final_weight) if self.final_weight is not None else None,
            "eligible_for_audit": self.eligible_for_audit,
            "finalised_date": self.finalised_date.isoformat() if self.finalised_date else None,
        }
