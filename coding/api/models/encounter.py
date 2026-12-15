
import uuid
from coding.api.extensions import db


class EncounterModel(db.Model):
    __tablename__ = "encounter"

    enc_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    patient_ref = db.Column(db.String(50), nullable=False)

    setting = db.Column(
        db.String(20),
        nullable=False
    )

    admit_date = db.Column(db.Date, nullable=True)
    discharge_date = db.Column(db.Date, nullable=True)
    dos = db.Column(db.Date, nullable=True)

    payer = db.Column(db.String(100), nullable=True)

    status = db.Column(
        db.String(20),
        nullable=False,
        default="open"
    )
