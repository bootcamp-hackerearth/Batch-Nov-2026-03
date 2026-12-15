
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
