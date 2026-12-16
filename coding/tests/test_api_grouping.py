
from datetime import date
from decimal import Decimal

import pytest

from coding import create_app
from coding.extensions import db

from coding.models.reference import CodeSetModel, CodeModel
from coding.models.encounter import EncounterModel
from coding.models.final_code import FinalCodeModel

from coding.models.drg import (
    DRGCodeSetModel,
    DRGCodeModel,
    DRGRuleModel,
    DRGResultModel,
)


ENC_ID = "TEST-DRG-ENC-001"
ENDPOINT = f"/api/v1/encounters/{ENC_ID}/group"


@pytest.fixture
def app():

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
    })

    with app.app_context():

        db.create_all()

        db.session.add_all([
            CodeSetModel(
                code_set_id="TEST-CM",
                system="ICD10CM",
                version="FY2025",
                effective_from=date(2025, 4, 1),
                effective_to=date(2025, 9, 30)
            ),
            CodeSetModel(
                code_set_id="TEST-PCS",
                system="ICD10PCS",
                version="FY2025",
                effective_from=date(2025, 4, 1),
                effective_to=date(2025, 9, 30)
            ),
            DRGCodeSetModel(
                drg_code_set_id="TEST-DRG",
                version="FY2025_APR",
                effective_from=date(2025, 4, 1),
                effective_to=date(2025, 9, 30),
                source_file="synthetic_test.txt"
            ),
            EncounterModel(
                enc_id=ENC_ID,
                patient_ref="TEST-PATIENT",
                setting="inpatient",
                admit_date=date(2025, 5, 12),
                discharge_date=date(2025, 5, 15),
                payer="TEST-PAYER",
                status="final"
            ),
        ])

        db.session.flush()

        db.session.add_all([
            CodeModel(
                code_set_id="TEST-CM",
                code="K3530",
                description="Acute appendicitis",
                billable=True
            ),
            CodeModel(
                code_set_id="TEST-CM",
                code="J189",
                description="Pneumonia",
                billable=True
            ),
            CodeModel(
                code_set_id="TEST-PCS",
                code="0DTJ4ZZ",
                description="Resection of appendix",
                billable=True
            ),
            DRGCodeModel(
                drg_code_set_id="TEST-DRG",
                drg_code="399",
                description="Appendix procedures",
                relative_weight=Decimal("1.1238")
            ),
        ])

        db.session.flush()

        db.session.add_all([
            DRGRuleModel(
                drg_code_set_id="TEST-DRG",
                diagnosis_code="K3530",
                procedure_code="0DTJ4ZZ",
                drg_code="399"
            ),
            FinalCodeModel(
                enc_id=ENC_ID,
                seq=1,
                code="K3530",
                code_set_id="TEST-CM",
                type="dx",
                poa="Y"
            ),
            FinalCodeModel(
                enc_id=ENC_ID,
                seq=2,
                code="0DTJ4ZZ",
                code_set_id="TEST-PCS",
                type="px",
                poa=None
            ),
        ])

        db.session.commit()

        yield app

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def assert_no_grouping_result():

    assert db.session.get(
        DRGResultModel, ENC_ID
    ) is None


def test_successful_grouping(client):

    response = client.post(ENDPOINT)

    assert response.status_code == 200

    assert response.get_json() == {
        "drg_code": "399",
        "drg_version": "FY2025_APR"
    }


def test_grouping_result_persistence(client):

    response = client.post(ENDPOINT)

    assert response.status_code == 200

    result = db.session.get(
        DRGResultModel, ENC_ID
    )

    assert result is not None
    assert result.drg_code == "399"
    assert result.drg_version == "FY2025_APR"
    assert result.drg_code_set_id == "TEST-DRG"
    assert result.grouped_at is not None


def test_grouping_idempotency(client):

    first = client.post(ENDPOINT)

    assert first.status_code == 200

    result = db.session.get(
        DRGResultModel, ENC_ID
    )

    original_timestamp = result.grouped_at

    for _ in range(3):

        repeated = client.post(ENDPOINT)

        assert repeated.status_code == 200
        assert repeated.get_json() == first.get_json()

    db.session.expire_all()

    records = DRGResultModel.query.filter_by(
        enc_id=ENC_ID
    ).all()

    assert len(records) == 1
    assert records[0].grouped_at == original_timestamp


def test_unknown_encounter(client):

    response = client.post(
        "/api/v1/encounters/UNKNOWN/group"
    )

    assert response.status_code == 404
    assert_no_grouping_result()


@pytest.mark.parametrize(
    "status",
    ["open", "suggested", "queried", "coded"]
)
def test_encounter_not_finalised(client, status):

    encounter = db.session.get(
        EncounterModel, ENC_ID
    )

    encounter.status = status
    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_outpatient_grouping_rejected(client):

    encounter = db.session.get(
        EncounterModel, ENC_ID
    )

    encounter.setting = "outpatient"
    encounter.dos = date(2025, 5, 15)

    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_missing_discharge_date(client):

    encounter = db.session.get(
        EncounterModel, ENC_ID
    )

    encounter.discharge_date = None
    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_missing_principal_diagnosis(client):

    principal = db.session.get(
        FinalCodeModel, (ENC_ID, 1)
    )

    db.session.delete(principal)
    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_missing_procedure(client):

    procedure = db.session.get(
        FinalCodeModel, (ENC_ID, 2)
    )

    db.session.delete(procedure)
    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_multiple_procedures(client):

    db.session.add(
        FinalCodeModel(
            enc_id=ENC_ID,
            seq=3,
            code="0DTJ4ZZ",
            code_set_id="TEST-PCS",
            type="px",
            poa=None
        )
    )

    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_secondary_diagnosis_unsupported(client):

    db.session.add(
        FinalCodeModel(
            enc_id=ENC_ID,
            seq=3,
            code="J189",
            code_set_id="TEST-CM",
            type="dx",
            poa="Y"
        )
    )

    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_unsupported_discharge_date(client):

    encounter = db.session.get(
        EncounterModel, ENC_ID
    )

    encounter.admit_date = date(2024, 5, 12)
    encounter.discharge_date = date(2024, 5, 15)

    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_missing_grouping_rule(client):

    rule = db.session.get(
        DRGRuleModel,
        ("TEST-DRG", "K3530", "0DTJ4ZZ")
    )

    db.session.delete(rule)
    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_missing_relative_weight(client):

    record = db.session.get(
        DRGCodeModel,
        ("TEST-DRG", "399")
    )

    record.relative_weight = None
    db.session.commit()

    response = client.post(ENDPOINT)

    assert response.status_code == 422
    assert_no_grouping_result()


def test_encounter_status_preserved(client):

    response = client.post(ENDPOINT)

    assert response.status_code == 200

    encounter = db.session.get(
        EncounterModel, ENC_ID
    )

    assert encounter.status == "final"

    assert db.session.get(
        DRGResultModel, ENC_ID
    ) is not None
