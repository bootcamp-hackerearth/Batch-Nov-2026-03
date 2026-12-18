from uuid import uuid4
from datetime import datetime, timezone, timedelta

from coding.extensions import db
from config import QUERY_DUE_HOURS


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class SuggestionModel(db.Model):
    __tablename__ = "suggestion"

    sugg_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        nullable=False
    )

    code = db.Column(
        db.String(20), nullable=False
    )

    code_set_id = db.Column(
        db.String(64), nullable=False
    )

    type = db.Column(
        db.String(10), nullable=False
    )

    confidence = db.Column(
        db.Numeric(4, 3), nullable=False
    )

    evidence_note_id = db.Column(
        db.String(36),
        db.ForeignKey("note.note_id"),
        nullable=False
    )

    evidence_sentence_no = db.Column(
        db.Integer, nullable=False
    )

    evidence_text = db.Column(
        db.Text, nullable=False
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="pending"
    )
    coder_id = db.Column(
        db.String(100),
        nullable=True
    )

    decided_at = db.Column(
        db.DateTime,
        nullable=True
    )
    encounter = db.relationship("EncounterModel")
    evidence_note = db.relationship("NoteModel")

    __table_args__ = (
        db.ForeignKeyConstraint(
            ["code_set_id", "code"],
            ["code.code_set_id", "code.code"],
            name="fk_suggestion_reference_code"
        ),
        db.CheckConstraint(
            "type IN ('dx', 'px')",
            name="ck_suggestion_type"
        ),
        db.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_suggestion_confidence"
        ),
        db.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', 'queried')",
            name="ck_suggestion_status"
        ),
        db.Index(
            "ix_suggestion_encounter_status",
            "enc_id", "status"
        ),
    )


class QueryModel(db.Model):
    __tablename__ = "query"

    query_id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )

    enc_id = db.Column(
        db.String(36),
        db.ForeignKey("encounter.enc_id"),
        nullable=False
    )

    question = db.Column(
        db.Text, nullable=False
    )

    options = db.Column(
        db.JSON, nullable=False
    )

    response = db.Column(
        db.Text, nullable=True
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="open"
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now
    )

    due_at = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: utc_now() + timedelta(
            hours=QUERY_DUE_HOURS
        )
    )
    sugg_id = db.Column(
        db.String(36),
        db.ForeignKey("suggestion.sugg_id"),
        nullable=True,
        index=True
    )

    clinician_id = db.Column(
        db.String(100),
        nullable=True
    )

    responded_at = db.Column(
        db.DateTime,
        nullable=True
    )

    escalated_at = db.Column(
        db.DateTime,
        nullable=True
    )

    advisor_notification_status = db.Column(
        db.String(20),
        nullable=True
    )

    advisor_notified_at = db.Column(
        db.DateTime,
        nullable=True
    )

    suggestion = db.relationship("SuggestionModel")
    encounter = db.relationship("EncounterModel")

    __table_args__ = (
        db.CheckConstraint(
            "status IN ('open', 'answered', 'escalated', 'closed')",
            name="ck_query_status"
        ),
        db.CheckConstraint(
            "due_at >= created_at",
            name="ck_query_due_date"
        ),
        db.CheckConstraint(
            "advisor_notification_status IS NULL OR "
            "advisor_notification_status IN ('pending', 'delivered')",
            name="ck_query_notification_status"
        ),
        db.CheckConstraint(
            "escalated_at IS NULL OR escalated_at >= due_at",
            name="ck_query_escalation_time"
        ),
        db.CheckConstraint(
            "(advisor_notification_status IS NULL "
            "AND advisor_notified_at IS NULL) OR "
            "(advisor_notification_status IS NOT NULL "
            "AND escalated_at IS NOT NULL AND "
            "((advisor_notification_status = 'pending' "
            "AND advisor_notified_at IS NULL) OR "
            "(advisor_notification_status = 'delivered' "
            "AND advisor_notified_at IS NOT NULL "
            "AND advisor_notified_at >= escalated_at)))",
            name="ck_query_notification_consistency"
        ),
        db.Index(
            "ix_query_encounter_status",
            "enc_id", "status"
        ),
        db.Index(
            "ix_query_status_due",
            "status", "due_at"
        ),
    )