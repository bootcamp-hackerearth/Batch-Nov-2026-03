from datetime import datetime, timedelta, timezone
import pytest
import app
from extensions import db
from coding.models import Encounter, Query
from coding.api.queries import process_overdue_queries


@pytest.fixture
def test_app(monkeypatch):
    monkeypatch.setattr(app, "DATABASE_URL", "sqlite:///:memory:")

    application = app.create_app()
    application.config["TESTING"] = True

    with application.app_context():
        assert db.engine.url.database == ":memory:"
        db.create_all()

        encounter = Encounter(
            enc_id="ENC001",
            patient_ref="TEST001",
            setting="inpatient",
            status="queried"
        )

        db.session.add(encounter)
        db.session.commit()

        yield application

        db.session.remove()


@pytest.mark.parametrize("status, hours, expected", [
    ("open", -1, "escalated"),
    ("open", 2, "open"),
    ("answered", -1, "answered"),
    ("closed", -1, "closed"),
    ("escalated", -1, "escalated")
])
def test_escalation(test_app, status, hours, expected):
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    query = Query(
        enc_id="ENC001",
        question="Confirm diagnosis",
        options=["J189", "J180"],
        status=status,
        created_at=now - timedelta(hours=50),
        due_at=now + timedelta(hours=hours)
    )

    db.session.add(query)
    db.session.commit()

    result = process_overdue_queries()

    assert query.status == expected

    if status == "open" and hours < 0:
        assert result == [query.query_id]
    else:
        assert result == []


def test_advisor_alert_lifecycle(test_app):
    client = test_app.test_client()
    runner = test_app.test_cli_runner()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    created = now - timedelta(hours=49)
    db.session.add(Query(
        query_id="Q-DEMO", enc_id="ENC001", question="Private demo question",
        options=["Yes", "No"], status="open", created_at=created,
        due_at=created + timedelta(hours=48)
    ))
    db.session.commit()

    def inbox():
        result = runner.invoke(args=["advisor-alerts", "--once"])
        assert result.exit_code == 0, result.exception
        return result.output

    assert "Active alerts: 0" in inbox()
    response = client.post("/api/v1/queries/escalate")
    assert response.status_code == 200
    assert response.get_json()["query_ids"] == ["Q-DEMO"]
    assert process_overdue_queries() == []
    for _ in range(2):
        output = inbox()
        assert output.count("ADVISOR ALERT | Query Q-DEMO") == 1
        assert "Private demo question" not in output

    url = "/api/v1/queries/Q-DEMO/close"
    denied = client.post(url, json={"reviewer_id": "C1", "reviewer_role": "coder"})
    assert denied.status_code == 422
    assert "Active alerts: 1" in inbox()
    closed = client.post(url, json={
        "reviewer_id": "A1", "reviewer_role": "physician_advisor"
    })
    assert closed.status_code == 200, closed.get_data(as_text=True)
    assert "Active alerts: 0" in inbox()


def test_advisor_no_duplicate_polls(capsys):
    from coding.api.advisor import show_alerts

    rows = [("Q1", "2026-01-01T00:00:00Z")]
    previous = show_alerts(rows, set())
    previous = show_alerts(rows, previous)
    assert show_alerts([], previous) == set()
    output = capsys.readouterr().out
    assert output.count("ADVISOR ALERT") == 1
    assert output.count("Cleared | Query Q1") == 1


def test_no_duplicate_escalation(test_app):
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    query = Query(
        enc_id="ENC001",
        question="Confirm diagnosis",
        options=["J189", "J180"],
        status="open",
        created_at=now - timedelta(hours=50),
        due_at=now - timedelta(hours=2)
    )

    db.session.add(query)
    db.session.commit()

    assert len(process_overdue_queries()) == 1
    assert process_overdue_queries() == []