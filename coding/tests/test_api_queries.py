import pytest
from datetime import date, datetime

from coding import create_app
from coding.extensions import db
from coding.models.reference import CodeSetModel, CodeModel
from coding.models.encounter import EncounterModel, NoteModel
from coding.models.suggestion import SuggestionModel, QueryModel


ENC_ID = "TEST-ENC-001"
SUGG_ID = "TEST-SUGG-001"
QUERY_ID = "TEST-QUERY-001"

QUERY_URL = f"/api/v1/encounters/{ENC_ID}/queries"
RESPONSE_URL = f"/api/v1/queries/{QUERY_ID}/response"

VALID_QUERY = {
    "question": "Please clarify the diagnosis.",
    "options": ["J189", "Other"]
}

VALID_RESPONSE = {
    "response": "J189",
    "clinician_id": "TEST-CLINICIAN"
}


@pytest.fixture
def app():

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"
    })

    with app.app_context():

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
            enc_id=ENC_ID,
            patient_ref="TEST-PATIENT",
            setting="inpatient",
            admit_date=date(2025, 5, 12),
            discharge_date=date(2025, 5, 15),
            payer="TEST-PAYER",
            status="queried"
        )

        db.session.add_all([code, encounter])
        db.session.flush()

        note = NoteModel(
            note_id="TEST-NOTE-001",
            enc_id=ENC_ID,
            author_role="physician",
            text="Patient diagnosed with pneumonia.",
            signed_at=datetime(2025, 5, 15, 10, 0)
        )

        db.session.add(note)
        db.session.flush()

        suggestion = SuggestionModel(
            sugg_id=SUGG_ID,
            enc_id=ENC_ID,
            code="J189",
            code_set_id="TEST-CM",
            type="dx",
            confidence=0.574,
            evidence_note_id="TEST-NOTE-001",
            evidence_sentence_no=1,
            evidence_text="Patient diagnosed with pneumonia.",
            status="queried"
        )

        db.session.add(suggestion)
        db.session.flush()

        query = QueryModel(
            query_id=QUERY_ID,
            enc_id=ENC_ID,
            sugg_id=SUGG_ID,
            question="Please clarify the diagnosis.",
            options=["J189", "Other"],
            status="open"
        )

        db.session.add(query)
        db.session.commit()

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


# QUERY CREATION TESTS


def test_create_query_success(client, app):

    response = client.post(
        QUERY_URL,
        json=VALID_QUERY
    )

    assert response.status_code == 201

    data = response.get_json()

    assert "query_id" in data
    assert "due_at" in data

    with app.app_context():

        query = db.session.get(
            QueryModel, data["query_id"]
        )

        assert query is not None
        assert query.status == "open"
        assert query.enc_id == ENC_ID

        hours = (
            query.due_at - query.created_at
        ).total_seconds() / 3600

        assert hours == pytest.approx(48, abs=0.001)


@pytest.mark.parametrize("options", [
    [],
    ["J189"],
    ["J189", "J189"],
    ["J189", "j189"],
    ["J189", ""],
    ["J189", 123],
    "J189"
])
def test_create_query_invalid_options(client, options):

    response = client.post(
        QUERY_URL,
        json={
            "question": "Please clarify.",
            "options": options
        }
    )

    assert response.status_code == 422


def test_create_query_missing_question(client):

    response = client.post(
        QUERY_URL,
        json={"options": ["Yes", "No"]}
    )

    assert response.status_code == 422


def test_create_query_unknown_encounter(client):

    response = client.post(
        "/api/v1/encounters/UNKNOWN/queries",
        json=VALID_QUERY
    )

    assert response.status_code == 404


def test_create_query_finalised_encounter(client, app):

    with app.app_context():

        encounter = db.session.get(
            EncounterModel, ENC_ID
        )

        encounter.status = "final"
        db.session.commit()

    response = client.post(
        QUERY_URL,
        json=VALID_QUERY
    )

    assert response.status_code == 409


def test_create_query_invalid_json(client):

    response = client.post(
        QUERY_URL,
        data="invalid-json",
        content_type="application/json"
    )

    assert response.status_code == 400


# CLINICIAN RESPONSE TESTS


def test_clinician_response_success(client, app):

    response = client.post(
        RESPONSE_URL,
        json=VALID_RESPONSE
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "answered"

    with app.app_context():

        query = db.session.get(QueryModel, QUERY_ID)

        assert query.status == "answered"
        assert query.response == "J189"
        assert query.clinician_id == "TEST-CLINICIAN"
        assert query.responded_at is not None

        suggestion = db.session.get(
            SuggestionModel, SUGG_ID
        )

        assert suggestion.status == "pending"

        encounter = db.session.get(
            EncounterModel, ENC_ID
        )

        assert encounter.status == "suggested"


def test_duplicate_clinician_response(client):

    first = client.post(
        RESPONSE_URL,
        json=VALID_RESPONSE
    )

    second = client.post(
        RESPONSE_URL,
        json=VALID_RESPONSE
    )

    assert first.status_code == 200
    assert second.status_code == 409


def test_invalid_response_option(client, app):

    response = client.post(
        RESPONSE_URL,
        json={
            "response": "Invalid option",
            "clinician_id": "TEST-CLINICIAN"
        }
    )

    assert response.status_code == 422

    with app.app_context():

        query = db.session.get(QueryModel, QUERY_ID)

        assert query.status == "open"
        assert query.response is None


def test_missing_clinician_id(client):

    response = client.post(
        RESPONSE_URL,
        json={"response": "J189"}
    )

    assert response.status_code == 422


def test_missing_response(client):

    response = client.post(
        RESPONSE_URL,
        json={"clinician_id": "TEST-CLINICIAN"}
    )

    assert response.status_code == 422


def test_unknown_query(client):

    response = client.post(
        "/api/v1/queries/UNKNOWN/response",
        json=VALID_RESPONSE
    )

    assert response.status_code == 404


def test_closed_query(client, app):

    with app.app_context():

        query = db.session.get(QueryModel, QUERY_ID)
        query.status = "closed"

        db.session.commit()

    response = client.post(
        RESPONSE_URL,
        json=VALID_RESPONSE
    )

    assert response.status_code == 409


def test_response_finalised_encounter(client, app):

    with app.app_context():

        encounter = db.session.get(
            EncounterModel, ENC_ID
        )

        encounter.status = "final"
        db.session.commit()

    response = client.post(
        RESPONSE_URL,
        json=VALID_RESPONSE
    )

    assert response.status_code == 409


def test_response_invalid_json(client):

    response = client.post(
        RESPONSE_URL,
        data="invalid-json",
        content_type="application/json"
    )

    assert response.status_code == 400


def test_escalated_query_response(client, app):

    with app.app_context():

        query = db.session.get(QueryModel, QUERY_ID)
        query.status = "escalated"

        db.session.commit()

    response = client.post(
        RESPONSE_URL,
        json=VALID_RESPONSE
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "answered"


def test_clinician_does_not_auto_accept_code(client, app):

    response = client.post(
        RESPONSE_URL,
        json={
            "response": "Other",
            "clinician_id": "TEST-CLINICIAN"
        }
    )

    assert response.status_code == 200

    with app.app_context():

        suggestion = db.session.get(
            SuggestionModel, SUGG_ID
        )

        assert suggestion.status == "pending"
        assert float(suggestion.confidence) == pytest.approx(0.574)