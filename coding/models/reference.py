from coding.extensions import db


class CodeSetModel(db.Model):
    __tablename__ = "code_set"

    code_set_id = db.Column(
        db.String(64), primary_key=True
    )
    system = db.Column(
        db.String(20), nullable=False
    )
    version = db.Column(
        db.String(32), nullable=False
    )
    effective_from = db.Column(
        db.Date, nullable=False
    )
    effective_to = db.Column(
        db.Date, nullable=False
    )

    codes = db.relationship(
        "CodeModel",
        back_populates="code_set",
        lazy="select"
    )

    __table_args__ = (
        db.CheckConstraint(
            "effective_from <= effective_to",
            name="ck_code_set_valid_dates"
        ),
        db.Index(
            "ix_code_set_system_dates",
            "system",
            "effective_from",
            "effective_to"
        ),
    )


class CodeModel(db.Model):
    __tablename__ = "code"

    code_set_id = db.Column(
        db.String(64),
        db.ForeignKey("code_set.code_set_id"),
        primary_key=True
    )

    code = db.Column(
        db.String(20), primary_key=True
    )

    description = db.Column(
        db.Text, nullable=False
    )

    billable = db.Column(
        db.Boolean, nullable=False
    )

    code_set = db.relationship(
        "CodeSetModel",
        back_populates="codes"
    )