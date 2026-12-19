
from coding.api.extensions import db


class CodeSetModel(db.Model):
    __tablename__ = "code_set"

    code_set_id = db.Column(db.String(50), primary_key=True)
    system = db.Column(db.String(20), nullable=False)
    version = db.Column(db.String(30), nullable=False)
    effective_from = db.Column(db.Date, nullable=False)
    effective_to = db.Column(db.Date, nullable=True)

    codes = db.relationship(
        "CodeModel",
        back_populates="code_set",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    drg_references = db.relationship(
        "DRGReferenceModel",
        back_populates="code_set",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def to_dict(self):
        return {
            "code_set_id": self.code_set_id,
            "system": self.system,
            "version": self.version,
            "effective_from": self.effective_from.isoformat() if self.effective_from else None,
            "effective_to": self.effective_to.isoformat() if self.effective_to else None,
        }
