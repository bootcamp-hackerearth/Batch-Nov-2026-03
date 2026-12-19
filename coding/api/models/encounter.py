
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

    notes = db.relationship(
        "NoteModel",
        back_populates="encounter",
        cascade="all, delete-orphan",
    )
    suggestions = db.relationship(
        "SuggestionModel",
        back_populates="encounter",
        cascade="all, delete-orphan",
    )
    queries = db.relationship(
        "QueryModel",
        back_populates="encounter",
        cascade="all, delete-orphan",
    )
    final_codes = db.relationship(
        "FinalCodeModel",
        back_populates="encounter",
        order_by="FinalCodeModel.seq",
        cascade="all, delete-orphan",
    )
    drg_result = db.relationship(
        "DRGResultModel",
        back_populates="encounter",
        uselist=False,
        cascade="all, delete-orphan",
    )
    audit_samples = db.relationship(
        "AuditSampleModel",
        back_populates="encounter",
        cascade="all, delete-orphan",
    )

    def to_dict(self, include_relations: bool = False):
        payload = {
            "enc_id": self.enc_id,
            "patient_ref": self.patient_ref,
            "setting": self.setting,
            "admit_date": self.admit_date.isoformat() if self.admit_date else None,
            "discharge_date": self.discharge_date.isoformat() if self.discharge_date else None,
            "dos": self.dos.isoformat() if self.dos else None,
            "payer": self.payer,
            "status": self.status,
        }
        if include_relations:
            payload["notes"] = [note.to_dict() for note in self.notes]
            payload["suggestions"] = [sugg.to_dict() for sugg in self.suggestions]
            payload["queries"] = [query.to_dict() for query in self.queries]
            payload["final_codes"] = [fc.to_dict() for fc in self.final_codes]
            payload["drg_result"] = self.drg_result.to_dict() if self.drg_result else None
        return payload
