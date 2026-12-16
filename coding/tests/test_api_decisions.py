import pytest
from datetime import date, datetime

from coding import create_app
from coding.extensions import db
from coding.models.reference import CodeSetModel, CodeModel
from coding.models.encounter import EncounterModel, NoteModel
from coding.models.suggestion import SuggestionModel


@pytest.fixture
def app():

    application = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"
    })

    with application.app_context():

        db.create_all()

        code_set = CodeSetModel(
            code_set_id="TEST-CM",
            system="ICD10CM",
            version="FY2025",
            effective_from=date(2025, 1, 1),
            effective_to=date(2025, 12, 31)
        )

        db.session.add(code_set)
        db.session.flush()

        code = CodeModel(
            code_set_id="TEST-CM",
            code="J189",
            description="Pneumonia",
            billable=True
        )

        encounter = EncounterModel(
            enc_id="TEST-ENC-001",
            patient_ref="TEST-PATIENT",
            setting="inpatient",
            admit_date=date(2025, 5, 12),
            discharge_date=date(2025, 5, 15),
            payer="TEST-PAYER",
            status="suggested"
        )

        db.session.add_all([code, encounter])
        db.session.flush()

        note = NoteModel(
            note_id="TEST-NOTE-001",
            enc_id="TEST-ENC-001",
            author_role="physician",
            text="Patient diagnosed with pneumonia.",
            signed_at=datetime(2025, 5, 15, 10, 0)
        )

        db.session.add(note)
        db.session.flush()

        suggestion = SuggestionModel(
            sugg_id="TEST-SUGG-001",
            enc_id="TEST-ENC-001",
            code="J189",
            code_set_id="TEST-CM",
            type="dx",
            confidence=0.90,
            evidence_note_id="TEST-NOTE-001",
            evidence_sentence_no=1,
            evidence_text="Patient diagnosed with pneumonia.",
            status="pending"
        )

        db.session.add(suggestion)
        db.session.commit()

        yield application

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


DECISION_URL = "/api/v1/suggestions/TEST-SUGG-001/decision"


def test_accept_suggestion(client):

    response = client.post(
        DECISION_URL,
        json={
            "decision": "accept",
            "coder_id": "TEST-CODER"
        }
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "accepted"

    suggestion = db.session.get(
        SuggestionModel, "TEST-SUGG-001"
    )

    assert suggestion.status == "accepted"
    assert suggestion.coder_id == "TEST-CODER"
    assert suggestion.decided_at is not None


def test_reject_suggestion(client):

    response = client.post(
        DECISION_URL,
        json={
            "decision": "reject",
            "coder_id": "TEST-CODER"
        }
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "rejected"

    suggestion = db.session.get(
        SuggestionModel, "TEST-SUGG-001"
    )

    assert suggestion.status == "rejected"
    assert suggestion.coder_id == "TEST-CODER"
    assert suggestion.decided_at is not None


def test_duplicate_decision(client):

    payload = {
        "decision": "accept",
        "coder_id": "TEST-CODER"
    }

    first = client.post(DECISION_URL, json=payload)
    second = client.post(DECISION_URL, json=payload)

    assert first.status_code == 200
    assert second.status_code == 409


def test_invalid_decision(client):

    response = client.post(
        DECISION_URL,
        json={
            "decision": "approve",
            "coder_id": "TEST-CODER"
        }
    )

    assert response.status_code == 422


def test_missing_coder_id(client):

    response = client.post(
        DECISION_URL,
        json={"decision": "accept"}
    )

    assert response.status_code == 422


def test_suggestion_not_found(client):

    response = client.post(
        "/api/v1/suggestions/UNKNOWN/decision",
        json={
            "decision": "accept",
            "coder_id": "TEST-CODER"
        }
    )

    assert response.status_code == 404


def test_queried_suggestion(client):

    suggestion = db.session.get(
        SuggestionModel, "TEST-SUGG-001"
    )

    suggestion.status = "queried"
    suggestion.confidence = 0.574
    db.session.commit()

    response = client.post(
        DECISION_URL,
        json={
            "decision": "accept",
            "coder_id": "TEST-CODER"
        }
    )

    assert response.status_code == 409


def test_finalised_encounter(client):

    encounter = db.session.get(
        EncounterModel, "TEST-ENC-001"
    )

    encounter.status = "final"
    db.session.commit()

    response = client.post(
        DECISION_URL,
        json={
            "decision": "accept",
            "coder_id": "TEST-CODER"
        }
    )

    assert response.status_code == 409


def test_invalid_json(client):

    response = client.post(
        DECISION_URL,
        data="invalid json",
        content_type="application/json"
    )

    assert response.status_code == 400