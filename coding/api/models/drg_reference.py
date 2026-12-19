"""MS-DRG reference table model populated from CMS Table 5 text files."""

from __future__ import annotations

from coding.api.extensions import db


class DRGReferenceModel(db.Model):
    __tablename__ = "drg_reference"

    code_set_id = db.Column(
        db.String(50),
        db.ForeignKey("code_set.code_set_id", name="fk_drg_reference_code_set"),
        primary_key=True,
    )
    drg_code = db.Column(db.String(20), primary_key=True)
    description = db.Column(db.Text, nullable=False)
    mdc = db.Column(db.String(10), nullable=True)
    drg_type = db.Column(db.String(10), nullable=True)
    weight = db.Column(db.Numeric(10, 4), nullable=True)

    code_set = db.relationship("CodeSetModel", back_populates="drg_references")

    def to_dict(self):
        return {
            "code_set_id": self.code_set_id,
            "drg_code": self.drg_code,
            "description": self.description,
            "mdc": self.mdc,
            "drg_type": self.drg_type,
            "weight": float(self.weight) if self.weight is not None else None,
            "version": self.code_set.version if self.code_set else None,
            "effective_from": (
                self.code_set.effective_from.isoformat()
                if self.code_set and self.code_set.effective_from
                else None
            ),
            "effective_to": (
                self.code_set.effective_to.isoformat()
                if self.code_set and self.code_set.effective_to
                else None
            ),
        }
