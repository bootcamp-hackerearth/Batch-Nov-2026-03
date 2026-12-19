
from coding.api.extensions import db


class CodeModel(db.Model):
    __tablename__ = "code"

    code_set_id = db.Column(
        db.String(50),
        db.ForeignKey("code_set.code_set_id"),
        primary_key=True
    )

    code = db.Column(db.String(20), primary_key=True)
    description = db.Column(db.Text, nullable=False)
    billable = db.Column(db.Boolean, nullable=False, default=False)

    code_set = db.relationship("CodeSetModel", back_populates="codes")

    def to_dict(self):
        return {
            "code_set_id": self.code_set_id,
            "code": self.code,
            "description": self.description,
            "billable": bool(self.billable),
        }
