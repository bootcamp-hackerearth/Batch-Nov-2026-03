from datetime import date, datetime
from decimal import Decimal

import pytest

from coding import create_app
from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.audit import AuditRecordModel


SAMPLE_URL = "/api/v1/audit/sample"
WORKLIST_URL = "/api/v1/audit/worklist"


@pytest.fixture
def app():

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"
    })

    with app.app_context():

        db.create_all()

        for i in range(20):

            enc_id = f"TEST-AUDIT-{i:03}"

            db.session.add(EncounterModel(
                enc_id=enc_id,
                patient_ref=f"TEST-PATIENT-{i}",
                setting="inpatient",
                admit_date=date(2025, 8, 10),
                discharge_date=date(2025, 8, 15),
                finalised_at=datetime(2025, 8, 15, 12),
                finalised_by="CODER-001",
                payer="TEST",
                status="final"
            ))

            db.session.flush()

            db.session.add(AuditRecordModel(
                enc_id=enc_id,
                initial_weight=Decimal("1.1238"),
                final_weight=Decimal("1.8092"),
                weight_delta=Decimal("0.6854"),
                status="eligible",
                evaluated_at=datetime(2025, 8, 15, 13),
                selected_for_audit=False
            ))

        db.session.commit()

        yield app

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def selected_id(client):

    response = client.post(
        SAMPLE_URL,
        json={"year": 2025, "month": 8}
    )

    assert response.status_code == 200

    records = client.get(WORKLIST_URL).get_json()

    assert len(records) == 2

    return records[0]["enc_id"]


def review_payload(**changes):

    payload = {
        "reviewer_id": "CODER-002",
        "outcome": "confirmed",
        "notes": "Independent audit review."
    }

    payload.update(changes)

    return payload


def test_monthly_sampling(client):

    response = client.post(
        SAMPLE_URL,
        json={"year": 2025, "month": 8}
    )

    assert response.status_code == 200

    result = response.get_json()

    assert result["eligible_count"] == 20
    assert result["selected_count"] == 2
    assert result["sample_pct"] == 10.0


def test_repeat_sampling(client, selected_id):

    before = client.get(WORKLIST_URL).get_json()

    response = client.post(
        SAMPLE_URL,
        json={"year": 2025, "month": 8}
    )

    assert response.status_code == 200

    after = client.get(WORKLIST_URL).get_json()

    assert before == after


def test_invalid_sampling_month(client):

    response = client.post(
        SAMPLE_URL,
        json={"year": 2025, "month": 13}
    )

    assert response.status_code == 422


def test_empty_worklist(client):

    response = client.get(WORKLIST_URL)

    assert response.status_code == 200
    assert response.get_json() == []


def test_invalid_worklist_status(client):

    response = client.get(
        WORKLIST_URL + "?status=invalid"
    )

    assert response.status_code == 422


def test_successful_review(client, selected_id):

    response = client.post(
        f"/api/v1/audit/{selected_id}/review",
        json=review_payload()
    )

    assert response.status_code == 200

    db.session.expire_all()

    record = db.session.get(
        AuditRecordModel, selected_id
    )

    assert record.reviewer_id == "CODER-002"
    assert record.review_outcome == "confirmed"
    assert record.reviewed_at is not None
    assert record.weight_delta == Decimal("0.6854")
    assert record.initial_weight == Decimal("1.1238")
    assert record.final_weight == Decimal("1.8092")


@pytest.mark.parametrize(
    "reviewer_id",
    ["CODER-001", " coder-001 "]
)
def test_self_review(client, selected_id, reviewer_id):

    response = client.post(
        f"/api/v1/audit/{selected_id}/review",
        json=review_payload(reviewer_id=reviewer_id)
    )

    assert response.status_code == 422

    record = db.session.get(
        AuditRecordModel, selected_id
    )

    assert record.reviewed_at is None


def test_duplicate_review(client, selected_id):

    url = f"/api/v1/audit/{selected_id}/review"

    first = client.post(
        url, json=review_payload()
    )

    assert first.status_code == 200

    second = client.post(
        url,
        json=review_payload(reviewer_id="CODER-003")
    )

    assert second.status_code == 409

    db.session.expire_all()

    record = db.session.get(
        AuditRecordModel, selected_id
    )

    assert record.reviewer_id == "CODER-002"


def test_unselected_encounter(client):

    response = client.post(
        "/api/v1/audit/TEST-AUDIT-000/review",
        json=review_payload()
    )

    assert response.status_code == 422


def test_unknown_encounter(client):

    response = client.post(
        "/api/v1/audit/UNKNOWN/review",
        json=review_payload()
    )

    assert response.status_code == 404


def test_missing_original_coder(client, selected_id):

    encounter = db.session.get(
        EncounterModel, selected_id
    )

    encounter.finalised_by = None
    db.session.commit()

    response = client.post(
        f"/api/v1/audit/{selected_id}/review",
        json=review_payload()
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "reviewer_id",
    [None, "", "   ", 123, "A" * 101]
)
def test_invalid_reviewer(client, selected_id, reviewer_id):

    response = client.post(
        f"/api/v1/audit/{selected_id}/review",
        json=review_payload(reviewer_id=reviewer_id)
    )

    assert response.status_code == 422


def test_invalid_outcome(client, selected_id):

    response = client.post(
        f"/api/v1/audit/{selected_id}/review",
        json=review_payload(outcome="invalid")
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "notes",
    [None, "", "   ", 123, "A" * 2001]
)
def test_invalid_notes(client, selected_id, notes):

    response = client.post(
        f"/api/v1/audit/{selected_id}/review",
        json=review_payload(notes=notes)
    )

    assert response.status_code == 422


def test_discrepancy_review(client, selected_id):

    response = client.post(
        f"/api/v1/audit/{selected_id}/review",
        json=review_payload(
            outcome="discrepancy",
            notes="Further coding investigation required."
        )
    )

    assert response.status_code == 200
    assert response.get_json()["outcome"] == "discrepancy"


def test_worklist_after_review(client, selected_id):

    response = client.post(
        f"/api/v1/audit/{selected_id}/review",
        json=review_payload()
    )

    assert response.status_code == 200

    pending = client.get(
        WORKLIST_URL + "?status=pending"
    ).get_json()

    reviewed = client.get(
        WORKLIST_URL + "?status=reviewed"
    ).get_json()

    all_records = client.get(
        WORKLIST_URL + "?status=all"
    ).get_json()

    assert len(pending) == 1
    assert len(reviewed) == 1
    assert len(all_records) == 2
    assert reviewed[0]["enc_id"] == selected_id


@pytest.mark.parametrize(
    "url",
    [
        SAMPLE_URL,
        "/api/v1/audit/TEST-AUDIT-000/review"
    ]
)
def test_invalid_json(client, url):

    response = client.post(
        url,
        data="invalid-json",
        content_type="application/json"
    )

    assert response.status_code == 400
