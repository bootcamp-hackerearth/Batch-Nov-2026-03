"""HTTP acceptance tests using an isolated in-memory database per test."""
from datetime import date, datetime, timedelta

import pytest
from flask import Flask

from coding.api.finalisation import finalisation_bp
from coding.models import Code, CodeSet, Encounter, FinalCode, Note, Query, Suggestion
from extensions import db


URL = "/api/v1/encounters/ENC001/finalise"


@pytest.fixture
def client():
    app = Flask(__name__)
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    db.init_app(app)
    app.register_blueprint(finalisation_bp)
    with app.app_context():
        db.create_all()
        dos = date(2026, 1, 15)
        db.session.add(CodeSet(
            code_set_id="TEST", system="ICD-10-CM", version="FY2026-OCT",
            effective_from=date(2025, 10, 1), effective_to=date(2026, 3, 31)
        ))
        db.session.add(Encounter(
            enc_id="ENC001", patient_ref="TEST001", setting="inpatient",
            status="coded", dos=dos, discharge_date=dos
        ))
        db.session.flush()
        db.session.add(Note(
            note_id="N1", enc_id="ENC001", author_role="physician",
            text="Pneumonia.", signed_at=datetime(2026, 1, 15)
        ))
        for code in ("J189", "I10"):
            db.session.add(Code(code_set_id="TEST", code=code,
                                description="Test diagnosis", billable=True))
        db.session.flush()
        db.session.add(Suggestion(
            enc_id="ENC001", code="J189", code_set_id="TEST", type="dx",
            confidence=1, evidence_note_id="N1", evidence_sentence_no=1,
            evidence_text="Pneumonia.", status="accepted"
        ))
        db.session.commit()
        yield app.test_client()
        db.session.remove()


def diagnosis():
    return dict(code="J189", type="dx", seq=1, poa="Y", is_principal=True)


def check_rejected(client, codes, reason):
    before = db.session.get(Encounter, "ENC001").status
    response = client.post(URL, json={"codes": codes})
    assert response.status_code == 422, response.get_data(as_text=True)
    assert response.is_json
    assert reason in response.get_json()["error"].lower(), response.get_json()
    db.session.remove()
    encounter = db.session.get(Encounter, "ENC001")
    assert encounter.status == before
    assert encounter.finalised_at is None
    assert FinalCode.query.filter_by(enc_id="ENC001").count() == 0


def test_valid_finalisation(client):
    response = client.post(URL, json={"codes": [diagnosis()]})
    assert response.status_code == 200, response.get_data(as_text=True)
    db.session.remove()
    encounter = db.session.get(Encounter, "ENC001")
    assert encounter.status == "final"
    assert encounter.finalised_at is not None
    assert FinalCode.query.filter_by(enc_id="ENC001").one().code == "J189"


def test_t02_open_query_returns_422(client):
    created = datetime(2026, 1, 15)
    db.session.add(Query(
        enc_id="ENC001", question="Confirm diagnosis?", options=["Yes", "No"],
        status="open", created_at=created, due_at=created + timedelta(hours=48)
    ))
    db.session.get(Encounter, "ENC001").status = "queried"
    db.session.commit()
    check_rejected(client, [diagnosis()], "unresolved")
    assert Query.query.filter_by(enc_id="ENC001").one().status == "open"


def test_t07_missing_poa_returns_422(client):
    code = diagnosis()
    del code["poa"]
    check_rejected(client, [code], "poa")


def test_t08_two_sequence_one_codes_return_422(client):
    check_rejected(client, [diagnosis(), dict(diagnosis(), code="I10")], "sequence")
