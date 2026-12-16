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