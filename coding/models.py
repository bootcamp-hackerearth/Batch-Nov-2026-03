from extensions import db
import coding.models


class CodeSet(db.Model):
    __tablename__ = "code_set"

    code_set_id = db.Column(db.String(64), primary_key=True)
    system = db.Column(db.String(20), nullable=False)
    version = db.Column(db.String(50), nullable=False)
    effective_from = db.Column(db.Date, nullable=False)
    effective_to = db.Column(db.Date)


class Code(db.Model):
    __tablename__ = "code"

    code_set_id = db.Column(
        db.String(64),
        db.ForeignKey("code_set.code_set_id"),
        primary_key=True
    )
    code = db.Column(db.String(32), primary_key=True)
    description = db.Column(db.Text, nullable=False)
    billable = db.Column(db.Boolean, nullable=False)