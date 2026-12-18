from coding.extensions import db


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

    code = db.Column(
        db.String(20),
        nullable=False
    )

    code_set_id = db.Column(
        db.String(64),
        nullable=False
    )

    type = db.Column(
        db.String(10),
        nullable=False
    )

    poa = db.Column(
        db.String(1),
        nullable=True
    )

    encounter = db.relationship("EncounterModel")

    __table_args__ = (

        db.ForeignKeyConstraint(
            ["code_set_id", "code"],
            ["code.code_set_id", "code.code"],
            name="fk_final_code_reference"
        ),

        db.CheckConstraint(
            "seq >= 1",
            name="ck_final_code_sequence"
        ),

        db.CheckConstraint(
            "type IN ('dx', 'px')",
            name="ck_final_code_type"
        ),

        db.CheckConstraint(
            "poa IS NULL OR poa IN ('Y', 'N', 'U', 'W')",
            name="ck_final_code_poa"
        ),

        db.CheckConstraint(
            "type != 'px' OR poa IS NULL",
            name="ck_final_code_procedure_poa"
        ),

    )