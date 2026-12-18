from datetime import datetime, timezone

from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.suggestion import QueryModel, utc_now


def escalate_overdue_queries(now=None):
    """
    Escalate unanswered queries that have reached their deadline.

    Notification status is recorded as pending.
    The caller is responsible for committing the transaction.
    """

    if now is None:
        now = utc_now()

    elif not isinstance(now, datetime):
        raise ValueError("Invalid escalation timestamp")

    elif now.tzinfo is not None:
        now = now.astimezone(
            timezone.utc
        ).replace(tzinfo=None)

    candidates = db.session.execute(
        db.select(
            QueryModel.enc_id,
            QueryModel.query_id
        )
        .where(
            QueryModel.status == "open",
            QueryModel.response.is_(None),
            QueryModel.due_at <= now
        )
        .order_by(
            QueryModel.enc_id,
            QueryModel.query_id
        )
    ).all()

    escalated_ids = []

    for enc_id, query_id in candidates:

        encounter = db.session.execute(
            db.select(EncounterModel)
            .where(
                EncounterModel.enc_id == enc_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()

        if encounter is None:
            continue

        if encounter.status == "final":
            continue

        query = db.session.execute(
            db.select(QueryModel)
            .where(
                QueryModel.query_id == query_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()

        if query is None:
            continue

        if (
            query.status != "open"
            or query.response is not None
            or query.due_at > now
        ):
            continue

        query.status = "escalated"
        query.escalated_at = now

        query.advisor_notification_status = "pending"
        query.advisor_notified_at = None

        encounter.status = "queried"

        escalated_ids.append(query.query_id)

    db.session.flush()

    return escalated_ids
