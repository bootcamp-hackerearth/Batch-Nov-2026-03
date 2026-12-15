from coding.api.extensions import db


class FinalCodeModel(db.Model):
    __tablename__ = "final_code"

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        primary_key=True
    )

    seq = db.Column(
        db.Integer,
        primary_key=True
    )

    code = db.Column(db.String(20), nullable=False)
    type = db.Column(db.String(2), nullable=False)
    poa = db.Column(db.String(1), nullable=True)