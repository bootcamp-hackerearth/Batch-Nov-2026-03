from datetime import date, datetime, timedelta, timezone

import pytest

from coding import create_app
from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.suggestion import QueryModel
from coding.routing.escalation import escalate_overdue_queries


NOW = datetime(2026, 12, 17, 12, 0)


@pytest.fixture
def app():

    application = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"
    })

    with application.app_context():

        db.create_all()

        yield application

        db.session.remove()
        db.drop_all()


def make_query(
    query_id="TEST-QUERY",
    status="open",
    due_at=NOW,
    encounter_status="queried"
):

    encounter = EncounterModel(
        enc_id="ENC-" + query_id,
        patient_ref="TEST-PATIENT",
        setting="inpatient",
        admit_date=date(2025, 5, 12),
        discharge_date=date(2025, 5, 15),
        payer="TEST",
        status=encounter_status
    )

    db.session.add(encounter)
    db.session.flush()

    query = QueryModel(
        query_id=query_id,
        enc_id=encounter.enc_id,
        question="Please clarify the diagnosis.",
        options=["Yes", "No"],
        status=status,
        created_at=due_at - timedelta(hours=48),
        due_at=due_at
    )

    if status in ("answered", "closed"):

        query.response = "Yes"
        query.clinician_id = "TEST-CLINICIAN"
        query.responded_at = due_at - timedelta(hours=1)

    db.session.add(query)
    db.session.commit()

    return query


def test_overdue_query_escalated(app):

    query = make_query(
        due_at=NOW - timedelta(hours=1)
    )

    assert escalate_overdue_queries(NOW) == [
        query.query_id
    ]

    assert query.status == "escalated"


def test_exact_deadline(app):

    query = make_query(due_at=NOW)

    escalate_overdue_queries(NOW)

    assert query.status == "escalated"


def test_before_deadline(app):

    query = make_query(
        due_at=NOW + timedelta(seconds=1)
    )

    assert escalate_overdue_queries(NOW) == []
    assert query.status == "open"


@pytest.mark.parametrize(
    "status",
    ["answered", "closed"]
)
def test_resolved_queries_unchanged(app, status):

    query = make_query(
        status=status,
        due_at=NOW - timedelta(hours=1)
    )

    assert escalate_overdue_queries(NOW) == []
    assert query.status == status


def test_duplicate_escalation_prevented(app):

    query = make_query()

    escalate_overdue_queries(NOW)

    original_timestamp = query.escalated_at

    db.session.commit()

    assert escalate_overdue_queries(
        NOW + timedelta(hours=1)
    ) == []

    assert query.escalated_at == original_timestamp


def test_escalation_timestamp(app):

    query = make_query()

    escalate_overdue_queries(NOW)

    assert query.escalated_at == NOW


def test_pending_advisor_notification(app):

    query = make_query()

    escalate_overdue_queries(NOW)

    assert query.advisor_notification_status == "pending"
    assert query.advisor_notified_at is None


def test_finalised_encounter_protected(app):

    query = make_query(
        encounter_status="final"
    )

    assert escalate_overdue_queries(NOW) == []
    assert query.status == "open"


def test_multiple_overdue_queries(app):

    first = make_query("QUERY-001")
    second = make_query("QUERY-002")

    result = escalate_overdue_queries(NOW)

    assert set(result) == {
        first.query_id,
        second.query_id
    }


def test_no_queries(app):

    assert escalate_overdue_queries(NOW) == []


def test_timezone_conversion(app):

    query = make_query()

    aware_now = NOW.replace(tzinfo=timezone.utc)

    escalate_overdue_queries(aware_now)

    assert query.escalated_at == NOW


@pytest.mark.parametrize(
    "invalid_timestamp",
    ["invalid", 123, True]
)
def test_invalid_timestamp(app, invalid_timestamp):

    with pytest.raises(ValueError):

        escalate_overdue_queries(invalid_timestamp)


def test_encounter_status_updated(app):

    query = make_query(
        encounter_status="suggested"
    )

    escalate_overdue_queries(NOW)

    assert query.encounter.status == "queried"


def test_escalation_persisted(app):

    query = make_query()

    query_id = query.query_id

    escalate_overdue_queries(NOW)

    db.session.commit()
    db.session.remove()

    stored = db.session.get(QueryModel, query_id)

    assert stored.status == "escalated"
    assert stored.escalated_at == NOW
    assert stored.advisor_notification_status == "pending"


def test_transaction_rollback(app):

    query = make_query()

    query_id = query.query_id

    escalate_overdue_queries(NOW)

    db.session.rollback()

    stored = db.session.get(QueryModel, query_id)

    assert stored.status == "open"
    assert stored.escalated_at is None
    assert stored.advisor_notification_status is None
