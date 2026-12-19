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
    code_set_id = db.Column(db.String(50), nullable=True)
    type = db.Column(db.String(2), nullable=False)
    poa = db.Column(db.String(1), nullable=True)
    is_principal = db.Column(db.Boolean, nullable=False, default=False)

    __table_args__ = (
        db.ForeignKeyConstraint(
            ["code_set_id", "code"],
            ["code.code_set_id", "code.code"],
            name="fk_final_code_code",
        ),
    )

    encounter = db.relationship("EncounterModel", back_populates="final_codes")
    code_ref = db.relationship(
        "CodeModel",
        foreign_keys="[FinalCodeModel.code_set_id, FinalCodeModel.code]",
        primaryjoin=(
            "and_(FinalCodeModel.code_set_id == CodeModel.code_set_id, "
            "FinalCodeModel.code == CodeModel.code)"
        ),
        viewonly=True,
    )

    def to_dict(self):
        return {
            "enc_id": self.enc_id,
            "seq": self.seq,
            "code": self.code,
            "code_set_id": self.code_set_id,
            "type": self.type,
            "description": self.code_ref.description if self.code_ref else None,
            "poa": self.poa,
            "is_principal": bool(self.is_principal),
        }