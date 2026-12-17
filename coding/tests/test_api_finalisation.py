from datetime import date, datetime, timedelta

import pytest

from coding import create_app
from coding.extensions import db
from coding.models.reference import CodeSetModel, CodeModel
from coding.models.encounter import EncounterModel, NoteModel
from coding.models.suggestion import SuggestionModel, QueryModel
from coding.models.final_code import FinalCodeModel


ENC_ID = "TEST-ENC-001"
SUGG_ID = "TEST-SUGG-001"
QUERY_ID = "TEST-QUERY-001"

URL = f"/api/v1/encounters/{ENC_ID}/finalise"

VALID_CODES = {
    "coder_id": "TEST-CODER",
    "codes": [
        {
            "code": "J189",
            "type": "dx",
            "poa": "Y"
        }
    ]
}


@pytest.fixture
def app():

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"
    })

    with app.app_context():

        db.create_all()

        # Reference code sets

        db.session.add_all([
            CodeSetModel(
                code_set_id="TEST-CM",
                system="ICD10CM",
                version="FY2025",
                effective_from=date(2025, 1, 1),
                effective_to=date(2025, 12, 31)
            ),
            CodeSetModel(
                code_set_id="TEST-PCS",
                system="ICD10PCS",
                version="FY2025",
                effective_from=date(2025, 1, 1),
                effective_to=date(2025, 12, 31)
            )
        ])

        db.session.flush()

        db.session.add_all([
            CodeModel(
                code_set_id="TEST-CM",
                code="J189",
                description="Pneumonia",
                billable=True
            ),
            CodeModel(
                code_set_id="TEST-CM",
                code="K3530",
                description="Acute appendicitis",
                billable=True
            ),
            CodeModel(
                code_set_id="TEST-CM",
                code="J18",
                description="Pneumonia category",
                billable=False
            ),
            CodeModel(
                code_set_id="TEST-PCS",
                code="0DTJ4ZZ",
                description="Resection of appendix",
                billable=True
            )
        ])

        # Test encounter

        encounter = EncounterModel(
            enc_id=ENC_ID,
            patient_ref="TEST-PATIENT",
            setting="inpatient",
            admit_date=date(2025, 5, 12),
            discharge_date=date(2025, 5, 15),
            payer="TEST-PAYER",
            status="suggested"
        )

        db.session.add(encounter)
        db.session.flush()

        # Clinical note

        note = NoteModel(
            note_id="TEST-NOTE-001",
            enc_id=ENC_ID,
            author_role="physician",
            text="Patient diagnosed with pneumonia.",
            signed_at=datetime(2025, 5, 15, 10, 0)
        )

        db.session.add(note)
        db.session.flush()

        # Accepted suggestion

        suggestion = SuggestionModel(
            sugg_id=SUGG_ID,
            enc_id=ENC_ID,
            code="J189",
            code_set_id="TEST-CM",
            type="dx",
            confidence=0.90,
            evidence_note_id="TEST-NOTE-001",
            evidence_sentence_no=1,
            evidence_text="Patient diagnosed with pneumonia.",
            status="accepted",
            coder_id="TEST-CODER",
            decided_at=datetime(2025, 5, 15, 12, 0)
        )

        db.session.add(suggestion)
        db.session.flush()

        # Answered clinical query

        created_at = datetime(2025, 5, 15, 10, 0)

        query = QueryModel(
            query_id=QUERY_ID,
            enc_id=ENC_ID,
            sugg_id=SUGG_ID,
            question="Please confirm the diagnosis.",
            options=["J189", "Other"],
            response="J189",
            status="answered",
            clinician_id="TEST-CLINICIAN",
            created_at=created_at,
            due_at=created_at + timedelta(hours=48),
            responded_at=created_at + timedelta(hours=1)
        )

        db.session.add(query)
        db.session.commit()

        yield app

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def assert_not_finalised():

    encounter = db.session.get(EncounterModel, ENC_ID)

    assert encounter.status != "final"

    final_codes = db.session.execute(
        db.select(FinalCodeModel).where(
            FinalCodeModel.enc_id == ENC_ID
        )
    ).scalars().all()

    assert len(final_codes) == 0


# 1. Successful finalisation

def test_successful_finalisation(client):

    response = client.post(URL, json=VALID_CODES)

    assert response.status_code == 200
    assert response.get_json()["status"] == "final"

    encounter = db.session.get(EncounterModel, ENC_ID)

    assert encounter.status == "final"

    final_code = db.session.get(
        FinalCodeModel, (ENC_ID, 1)
    )

    assert final_code.code == "J189"
    assert final_code.type == "dx"
    assert final_code.poa == "Y"
    assert final_code.code_set_id == "TEST-CM"

    query = db.session.get(QueryModel, QUERY_ID)

    assert query.status == "closed"
    assert query.response == "J189"


# 2. Duplicate finalisation

def test_duplicate_finalisation(client):

    first = client.post(URL, json=VALID_CODES)
    assert first.status_code == 200

    second = client.post(URL, json=VALID_CODES)
    assert second.status_code == 409

    rows = db.session.execute(
        db.select(FinalCodeModel)
    ).scalars().all()

    assert len(rows) == 1


# 3. Unknown encounter

def test_unknown_encounter(client):

    response = client.post(
        "/api/v1/encounters/UNKNOWN/finalise",
        json=VALID_CODES
    )

    assert response.status_code == 404


# 4. Unresolved clinical queries

@pytest.mark.parametrize("status", ["open", "escalated"])
def test_unresolved_query(client, status):

    query = db.session.get(QueryModel, QUERY_ID)
    query.status = status
    db.session.commit()

    response = client.post(URL, json=VALID_CODES)

    assert response.status_code == 422
    assert "unresolved clinical queries" in (
        response.get_json()["error"]
    )

    assert_not_finalised()


# 5. Unresolved suggestions

@pytest.mark.parametrize("status", ["pending", "queried"])
def test_unresolved_suggestion(client, status):

    suggestion = db.session.get(
        SuggestionModel, SUGG_ID
    )

    suggestion.status = status
    db.session.commit()

    response = client.post(URL, json=VALID_CODES)

    assert response.status_code == 422
    assert "awaiting coder review" in (
        response.get_json()["error"]
    )

    assert_not_finalised()


# 6. Invalid medical code

def test_invalid_code(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "INVALID123",
                "type": "dx",
                "poa": "Y"
            }
        ]
    })

    assert response.status_code == 422
    assert_not_finalised()


# 7. Non-billable medical code

def test_non_billable_code(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "J18",
                "type": "dx",
                "poa": "Y"
            }
        ]
    })

    assert response.status_code == 422
    assert_not_finalised()


# 8. Missing POA

def test_missing_poa(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "J189",
                "type": "dx"
            }
        ]
    })

    assert response.status_code == 422
    assert_not_finalised()


# 9. Invalid POA values

@pytest.mark.parametrize("poa", ["X", "", 123])
def test_invalid_poa(client, poa):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "J189",
                "type": "dx",
                "poa": poa
            }
        ]
    })

    assert response.status_code == 422
    assert_not_finalised()


# 10. Procedure cannot be principal diagnosis

def test_procedure_at_sequence_one(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "0DTJ4ZZ",
                "type": "px",
                "poa": None
            }
        ]
    })

    assert response.status_code == 422
    assert_not_finalised()


# 11. Duplicate medical codes

def test_duplicate_codes(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "J189",
                "type": "dx",
                "poa": "Y"
            },
            {
                "code": "J18.9",
                "type": "dx",
                "poa": "Y"
            }
        ]
    })

    assert response.status_code == 422
    assert_not_finalised()


# 12. Invalid code type

def test_invalid_code_type(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "J189",
                "type": "invalid",
                "poa": "Y"
            }
        ]
    })

    assert response.status_code == 422
    assert_not_finalised()


# 13. Valid diagnosis and procedure

def test_diagnosis_and_procedure(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "K3530",
                "type": "dx",
                "poa": "Y"
            },
            {
                "code": "0DTJ4ZZ",
                "type": "px",
                "poa": None
            }
        ]
    })

    assert response.status_code == 200

    diagnosis = db.session.get(
        FinalCodeModel, (ENC_ID, 1)
    )

    procedure = db.session.get(
        FinalCodeModel, (ENC_ID, 2)
    )

    assert diagnosis.code == "K3530"
    assert diagnosis.type == "dx"

    assert procedure.code == "0DTJ4ZZ"
    assert procedure.type == "px"
    assert procedure.poa is None
    assert procedure.code_set_id == "TEST-PCS"


# 14. Procedure must not contain POA

def test_procedure_with_poa(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "K3530",
                "type": "dx",
                "poa": "Y"
            },
            {
                "code": "0DTJ4ZZ",
                "type": "px",
                "poa": "Y"
            }
        ]
    })

    assert response.status_code == 422
    assert_not_finalised()


# 15. Empty or invalid codes list

@pytest.mark.parametrize("codes", [[], None, "J189", {}])
def test_invalid_codes_list(client, codes):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": codes
    })

    assert response.status_code == 422
    assert_not_finalised()


# 16. Invalid code entry

def test_invalid_code_entry(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": ["J189"]
    })

    assert response.status_code == 422
    assert_not_finalised()


# 17. Invalid JSON

def test_invalid_json(client):

    response = client.post(
        URL,
        data="invalid-json",
        content_type="application/json"
    )

    assert response.status_code == 400


# 18. Expired reference code set

def test_expired_reference_code(client):

    encounter = db.session.get(EncounterModel, ENC_ID)

    encounter.admit_date = date(2026, 5, 12)
    encounter.discharge_date = date(2026, 5, 15)

    db.session.commit()

    response = client.post(URL, json=VALID_CODES)

    assert response.status_code == 422
    assert_not_finalised()


# 19. Code normalisation

def test_code_normalisation(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": " j18.9 ",
                "type": "dx",
                "poa": "y"
            }
        ]
    })

    assert response.status_code == 200

    final_code = db.session.get(
        FinalCodeModel, (ENC_ID, 1)
    )

    assert final_code.code == "J189"
    assert final_code.poa == "Y"


# 20. Outpatient finalisation without POA

def test_outpatient_without_poa(client):

    encounter = db.session.get(EncounterModel, ENC_ID)

    encounter.setting = "outpatient"
    encounter.dos = date(2025, 5, 15)
    encounter.admit_date = None
    encounter.discharge_date = None

    db.session.commit()

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "J189",
                "type": "dx"
            }
        ]
    })

    assert response.status_code == 200

    final_code = db.session.get(
        FinalCodeModel, (ENC_ID, 1)
    )

    assert final_code.poa is None


# 21. Database consistency after failed validation

def test_no_partial_finalisation(client):

    response = client.post(URL, json={
        "coder_id": "TEST-CODER",
        "codes": [
            {
                "code": "J189",
                "type": "dx",
                "poa": "Y"
            },
            {
                "code": "INVALID123",
                "type": "dx",
                "poa": "Y"
            }
        ]
    })

    assert response.status_code == 422

    assert_not_finalised()

    query = db.session.get(QueryModel, QUERY_ID)

    assert query.status == "answered"


# 22. Missing finalising coder

def test_missing_coder_id(client):

    response = client.post(URL, json={
        "codes": VALID_CODES["codes"]
    })

    assert response.status_code == 422
    assert "coder_id" in response.get_json()["error"]
    assert_not_finalised()


# 23. Invalid finalising coder

@pytest.mark.parametrize(
    "coder_id",
    [None, "", "   ", 123, True, "A" * 101]
)
def test_invalid_coder_id(client, coder_id):

    response = client.post(URL, json={
        "coder_id": coder_id,
        "codes": VALID_CODES["codes"]
    })

    assert response.status_code == 422
    assert "coder_id" in response.get_json()["error"]
    assert_not_finalised()

    encounter = db.session.get(EncounterModel, ENC_ID)

    assert encounter.finalised_by is None
    assert encounter.finalised_at is None


# 24. Finalising coder identity and timestamp

def test_finalising_coder_identity(client):

    response = client.post(URL, json={
        "coder_id": "  CODER-001  ",
        "codes": VALID_CODES["codes"]
    })

    assert response.status_code == 200

    db.session.expire_all()

    encounter = db.session.get(EncounterModel, ENC_ID)

    assert encounter.status == "final"
    assert encounter.finalised_by == "CODER-001"
    assert encounter.finalised_at is not None
