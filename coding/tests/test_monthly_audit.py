from datetime import date, datetime
import pytest
import app
from extensions import db
from coding.models import Encounter, DRGResult


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(app, "DATABASE_URL", "sqlite:///:memory:")

    application = app.create_app()
    application.config["TESTING"] = True

    with application.app_context():
        assert db.engine.url.database == ":memory:"
        db.create_all()

        yield application.test_client()

        db.session.remove()


def add_encounters(count, initial_code="392", final_code="399"):
    for i in range(count):
        encounter = Encounter(
            enc_id=f"ENC{i:03}",
            patient_ref=f"PAT{i:03}",
            setting="inpatient",
            discharge_date=date(2025, 6, 5),
            status="final",
            initial_drg_code=initial_code,
            finalised_at=datetime(2026, 12, 16)
        )

        db.session.add(encounter)
        db.session.flush()

        result = DRGResult(
            enc_id=encounter.enc_id,
            drg_code=final_code,
            drg_version="FY2025-APR"
        )

        db.session.add(result)

    db.session.commit()


def test_ten_percent_sampling(client):
    add_encounters(10)

    response = client.get(
        "/api/v1/audit/monthly?year=2026&month=12"
    )

    data = response.get_json()

    assert response.status_code == 200
    assert data["total_encounters"] == 10
    assert data["eligible_encounters"] == 10
    assert data["selected_count"] == 1
    assert len(data["selected_ids"]) == 1


def test_hundred_encounters(client):
    add_encounters(100)

    response = client.get(
        "/api/v1/audit/monthly?year=2026&month=12"
    )

    data = response.get_json()

    assert data["eligible_encounters"] == 100
    assert data["selected_count"] == 10
    assert len(set(data["selected_ids"])) == 10


def test_no_eligible_encounters(client):
    add_encounters(10, "399", "399")

    response = client.get(
        "/api/v1/audit/monthly?year=2026&month=12"
    )

    data = response.get_json()

    assert data["evaluated_encounters"] == 10
    assert data["eligible_encounters"] == 0
    assert data["selected_count"] == 0


def test_empty_month(client):
    add_encounters(10)

    response = client.get(
        "/api/v1/audit/monthly?year=2026&month=11"
    )

    data = response.get_json()

    assert data["total_encounters"] == 0
    assert data["selected_count"] == 0


def test_invalid_month(client):
    response = client.get(
        "/api/v1/audit/monthly?year=2026&month=13"
    )

    assert response.status_code == 422


def test_repeated_sampling(client):
    add_encounters(10)

    url = "/api/v1/audit/monthly?year=2026&month=12"

    first = client.get(url).get_json()
    second = client.get(url).get_json()

    assert first["selected_count"] == 1
    assert first["selected_ids"] == second["selected_ids"]