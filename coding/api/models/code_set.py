
from coding.api.extensions import db


class CodeSetModel(db.Model):
    __tablename__ = "code_set"

    code_set_id = db.Column(db.String(50), primary_key=True)
    system = db.Column(db.String(20), nullable=False)
    version = db.Column(db.String(30), nullable=False)
    effective_from = db.Column(db.Date, nullable=False)
    effective_to = db.Column(db.Date, nullable=True)
