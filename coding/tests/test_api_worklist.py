from datetime import date, datetime, timedelta

import pytest

from coding import create_app
from coding.extensions import db
from coding.models.encounter import EncounterModel, NoteModel
from coding.models.reference import CodeSetModel, CodeModel
from coding.models.suggestion import SuggestionModel, QueryModel


NOW = datetime(2026, 12, 17, 12, 0)


@pytest.fixture
def app():

    application = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"
    })

    with application.app_context():

        db.create_all()

        db.session.add(CodeSetModel(
            code_set_id="TEST-CM",
            system="ICD10CM",
            version="FY2025",
            effective_from=date(2025, 1, 1),
            effective_to=date(2025, 12, 31)
        ))

        db.session.flush()

        db.session.add(CodeModel(
            code_set_id="TEST-CM",
            code="J189",
            description="Pneumonia",
            billable=True
        ))

        db.session.commit()

        yield application

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):

    return app.test_client()


def make_encounter(enc_id, status="queried"):

    encounter = EncounterModel(
        enc_id=enc_id,
        patient_ref="TEST-PATIENT",
        setting="inpatient",
        admit_date=date(2025, 5, 12),
        discharge_date=date(2025, 5, 15),
        payer="TEST",
        status=status
    )

    db.session.add(encounter)
    db.session.flush()

    return encounter


def add_query(encounter, status="open"):

    query = QueryModel(
        enc_id=encounter.enc_id,
        question="Please clarify the diagnosis.",
        options=["Yes", "No"],
        status=status,
        created_at=NOW - timedelta(hours=48),
        due_at=NOW
    )

    if status == "escalated":

        query.escalated_at = NOW
        query.advisor_notification_status = "pending"

    if status in ("answered", "closed"):

        query.response = "Yes"
        query.clinician_id = "TEST-CLINICIAN"
        query.responded_at = NOW

    db.session.add(query)
    db.session.commit()


def add_suggestion(encounter, status="pending"):

    note = NoteModel(
        enc_id=encounter.enc_id,
        author_role="physician",
        text="Patient diagnosed with pneumonia.",
        signed_at=NOW
    )

    db.session.add(note)
    db.session.flush()

    suggestion = SuggestionModel(
        enc_id=encounter.enc_id,
        code="J189",
        code_set_id="TEST-CM",
        type="dx",
        confidence=0.90,
        evidence_note_id=note.note_id,
        evidence_sentence_no=1,
        evidence_text=note.text,
        status=status
    )

    db.session.add(suggestion)
    db.session.commit()


def test_empty_worklist(client):

    response = client.get("/api/v1/worklist")

    assert response.status_code == 200
    assert response.get_json() == []


def test_invalid_status(client):

    response = client.get(
        "/api/v1/worklist?status=invalid"
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "status",
    ["open", "escalated"]
)
def test_standalone_unresolved_query(client, status):

    encounter = make_encounter("ENC-001")

    add_query(encounter, status)

    response = client.get(
        "/api/v1/worklist?status=queried"
    )

    assert response.status_code == 200

    assert response.get_json() == [{
        "enc_id": "ENC-001",
        "suggestion_count": 0,
        "open_queries": 1
    }]


@pytest.mark.parametrize(
    "status",
    ["answered", "closed"]
)
def test_resolved_query_excluded(client, status):

    encounter = make_encounter("ENC-001")

    add_query(encounter, status)

    response = client.get(
        "/api/v1/worklist?status=queried"
    )

    assert response.get_json() == []


def test_multiple_unresolved_queries(client):

    encounter = make_encounter("ENC-001")

    add_query(encounter, "open")
    add_query(encounter, "escalated")
    add_query(encounter, "answered")
    add_query(encounter, "closed")

    response = client.get(
        "/api/v1/worklist?status=queried"
    )

    assert response.get_json()[0]["open_queries"] == 2


def test_finalised_encounter_excluded(client):

    encounter = make_encounter(
        "ENC-001",
        status="final"
    )

    add_query(encounter, "open")
    add_suggestion(encounter, "queried")

    response = client.get(
        "/api/v1/worklist?status=queried"
    )

    assert response.get_json() == []


def test_default_pending_worklist(client):

    encounter = make_encounter("ENC-001")

    add_suggestion(encounter, "pending")

    response = client.get("/api/v1/worklist")

    assert response.get_json() == [{
        "enc_id": "ENC-001",
        "suggestion_count": 1,
        "open_queries": 0
    }]


def test_pending_with_escalated_query(client):

    encounter = make_encounter("ENC-001")

    add_suggestion(encounter, "pending")
    add_query(encounter, "escalated")

    response = client.get("/api/v1/worklist")

    assert response.get_json()[0]["open_queries"] == 1


def test_queried_suggestion_and_query(client):

    encounter = make_encounter("ENC-001")

    add_suggestion(encounter, "queried")
    add_query(encounter, "escalated")

    response = client.get(
        "/api/v1/worklist?status=queried"
    )

    assert response.get_json() == [{
        "enc_id": "ENC-001",
        "suggestion_count": 1,
        "open_queries": 1
    }]


@pytest.mark.parametrize(
    "status",
    ["accepted", "rejected"]
)
def test_suggestion_status_filter(client, status):

    encounter = make_encounter("ENC-001")

    add_suggestion(encounter, status)

    response = client.get(
        "/api/v1/worklist?status=" + status
    )

    assert response.get_json()[0]["suggestion_count"] == 1


def test_standalone_query_not_in_pending(client):

    encounter = make_encounter("ENC-001")

    add_query(encounter, "escalated")

    response = client.get("/api/v1/worklist")

    assert response.get_json() == []


def test_worklist_ordering(client):

    second = make_encounter("ENC-002")
    add_query(second, "open")

    first = make_encounter("ENC-001")
    add_query(first, "escalated")

    response = client.get(
        "/api/v1/worklist?status=queried"
    )

    assert [
        item["enc_id"]
        for item in response.get_json()
    ] == ["ENC-001", "ENC-002"]
