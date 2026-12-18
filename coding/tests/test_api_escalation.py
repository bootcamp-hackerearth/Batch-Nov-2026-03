from datetime import date, timedelta

import pytest

from coding import create_app
from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.suggestion import QueryModel, utc_now


BASE = "/api/v1/advisor/notifications"
ESCALATE = "/api/v1/queries/escalate"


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


@pytest.fixture
def client(app):

    return app.test_client()


def make_query(query_id="QUERY-001", overdue=True):

    now = utc_now()

    due_at = (
        now - timedelta(hours=1)
        if overdue
        else now + timedelta(hours=24)
    )

    encounter = EncounterModel(
        enc_id="ENC-" + query_id,
        patient_ref="TEST-PATIENT",
        setting="inpatient",
        admit_date=date(2025, 5, 12),
        discharge_date=date(2025, 5, 15),
        payer="TEST",
        status="queried"
    )

    db.session.add(encounter)
    db.session.flush()

    query = QueryModel(
        query_id=query_id,
        enc_id=encounter.enc_id,
        question="Please clarify the diagnosis.",
        options=["Yes", "No"],
        status="open",
        created_at=due_at - timedelta(hours=48),
        due_at=due_at
    )

    db.session.add(query)
    db.session.commit()

    return query


def test_empty_escalation(client):

    response = client.post(ESCALATE)

    assert response.status_code == 200
    assert response.get_json()["escalated_count"] == 0


def test_escalation_api(client):

    make_query()

    response = client.post(ESCALATE)

    assert response.status_code == 200

    assert response.get_json() == {
        "escalated_count": 1,
        "escalated_query_ids": ["QUERY-001"],
        "notifications_queued": 1
    }


def test_future_query_preserved(client):

    query = make_query(overdue=False)

    response = client.post(ESCALATE)

    assert response.get_json()["escalated_count"] == 0

    db.session.expire_all()

    assert query.status == "open"


def test_repeat_escalation(client):

    make_query()

    client.post(ESCALATE)

    response = client.post(ESCALATE)

    assert response.get_json()["escalated_count"] == 0
    assert response.get_json()["notifications_queued"] == 0


def test_empty_notifications(client):

    response = client.get(BASE)

    assert response.status_code == 200
    assert response.get_json() == []


def test_pending_notifications(client):

    make_query()

    client.post(ESCALATE)

    response = client.get(BASE)

    assert response.status_code == 200

    notification = response.get_json()[0]

    assert notification["notification_status"] == "pending"
    assert notification["requires_action"] is True


def test_acknowledgment(client):

    make_query()

    client.post(ESCALATE)

    response = client.post(
        BASE + "/QUERY-001/acknowledge"
    )

    assert response.status_code == 200
    assert response.get_json()["notification_status"] == "delivered"
    assert response.get_json()["advisor_notified_at"] is not None


def test_duplicate_acknowledgment(client):

    make_query()

    client.post(ESCALATE)

    url = BASE + "/QUERY-001/acknowledge"

    first = client.post(url).get_json()

    second = client.post(url).get_json()

    assert first == second


@pytest.mark.parametrize(
    "status, expected_count",
    [
        ("pending", 1),
        ("delivered", 1),
        ("all", 2)
    ]
)
def test_notification_filters(
    client, status, expected_count
):

    make_query("QUERY-001")
    make_query("QUERY-002")

    client.post(ESCALATE)

    client.post(
        BASE + "/QUERY-001/acknowledge"
    )

    response = client.get(
        BASE + "?status=" + status
    )

    assert response.status_code == 200
    assert len(response.get_json()) == expected_count


def test_invalid_notification_filter(client):

    response = client.get(
        BASE + "?status=invalid"
    )

    assert response.status_code == 422


def test_unknown_query_acknowledgment(client):

    response = client.post(
        BASE + "/UNKNOWN/acknowledge"
    )

    assert response.status_code == 404


def test_non_escalated_acknowledgment(client):

    make_query(overdue=False)

    response = client.post(
        BASE + "/QUERY-001/acknowledge"
    )

    assert response.status_code == 422


def test_acknowledgment_does_not_resolve_query(client):

    query = make_query()

    client.post(ESCALATE)

    client.post(
        BASE + "/QUERY-001/acknowledge"
    )

    db.session.expire_all()

    assert query.status == "escalated"
    assert query.advisor_notification_status == "delivered"


def test_late_response_preserves_history(client):

    query = make_query()

    client.post(ESCALATE)

    client.post(
        BASE + "/QUERY-001/acknowledge"
    )

    db.session.expire_all()

    original_timestamp = query.escalated_at

    response = client.post(
        "/api/v1/queries/QUERY-001/response",
        json={
            "response": "Yes",
            "clinician_id": "TEST-CLINICIAN"
        }
    )

    assert response.status_code == 200

    db.session.expire_all()

    assert query.status == "answered"
    assert query.escalated_at == original_timestamp

    notifications = client.get(
        BASE + "?status=delivered"
    ).get_json()

    assert notifications[0]["requires_action"] is False


def test_cli_empty_database(app):

    runner = app.test_cli_runner()

    result = runner.invoke(
        args=["escalate-queries"]
    )

    assert result.exit_code == 0
    assert "Escalated queries: 0" in result.output


def test_cli_escalates_overdue_query(app):

    query = make_query()

    runner = app.test_cli_runner()

    result = runner.invoke(
        args=["escalate-queries"]
    )

    assert result.exit_code == 0
    assert "Escalated queries: 1" in result.output

    db.session.expire_all()

    assert query.status == "escalated"
    assert query.advisor_notification_status == "pending"


def test_cli_duplicate_prevention(app):

    make_query()

    runner = app.test_cli_runner()

    first = runner.invoke(
        args=["escalate-queries"]
    )

    second = runner.invoke(
        args=["escalate-queries"]
    )

    assert first.exit_code == 0
    assert second.exit_code == 0
    assert "Escalated queries: 1" in first.output
    assert "Escalated queries: 0" in second.output
