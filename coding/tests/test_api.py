"""Comprehensive Flask API & workflow integration tests."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from flask_migrate import downgrade as alembic_downgrade
from flask_migrate import upgrade as alembic_upgrade

from coding.api import create_app
from coding.api.extensions import db
from coding.api.models import CodeModel, CodeSetModel
from coding.api.services.code_validation_service import clear_code_set_cache

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = str(REPO_ROOT / "migrations")


@pytest.fixture()
def app():
    clear_code_set_cache()
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        }
    )
    with application.app_context():
        db.create_all()
        _seed_reference_codes()
        yield application
        db.session.remove()
        db.drop_all()
    clear_code_set_cache()


@pytest.fixture()
def client(app):
    return app.test_client()


def _seed_reference_codes() -> None:
    """Seed representative FY2025-APR ICD-10-CM and ICD-10-PCS codes."""
    cm_set = CodeSetModel(
        code_set_id="icd10cm_fy2025_apr",
        system="ICD-10-CM",
        version="FY2025-APR",
        effective_from=date(2025, 4, 1),
        effective_to=date(2025, 9, 30),
    )
    pcs_set = CodeSetModel(
        code_set_id="icd10pcs_fy2025_apr",
        system="ICD-10-PCS",
        version="FY2025-APR",
        effective_from=date(2025, 4, 1),
        effective_to=date(2025, 9, 30),
    )
    db.session.add_all([cm_set, pcs_set])
    db.session.flush()

    codes = [
        # Non-billable header
        CodeModel(
            code_set_id="icd10cm_fy2025_apr",
            code="J18",
            description="Pneumonia, unspecified organism",
            billable=False,
        ),
        # Billable diagnosis (high-confidence match in Assessment section)
        CodeModel(
            code_set_id="icd10cm_fy2025_apr",
            code="J189",
            description="Pneumonia, unspecified organism",
            billable=True,
        ),
        CodeModel(
            code_set_id="icd10cm_fy2025_apr",
            code="J181",
            description="Lobar pneumonia, unspecified organism",
            billable=True,
        ),
        # Billable diagnosis (will yield < 0.80 when mentioned in PMH/historical context)
        CodeModel(
            code_set_id="icd10cm_fy2025_apr",
            code="I10",
            description="Essential (primary) hypertension",
            billable=True,
        ),
        CodeModel(
            code_set_id="icd10cm_fy2025_apr",
            code="I109",
            description="Hypertensive condition related sibling",
            billable=True,
        ),
        CodeModel(
            code_set_id="icd10cm_fy2025_apr",
            code="I2102",
            description="ST elevation (STEMI) myocardial infarction involving left anterior descending coronary artery",
            billable=True,
        ),
        CodeModel(
            code_set_id="icd10cm_fy2025_apr",
            code="K3530",
            description="Acute appendicitis with localized peritonitis, without perforation or gangrene",
            billable=True,
        ),
        # Billable procedures
        CodeModel(
            code_set_id="icd10pcs_fy2025_apr",
            code="027034Z",
            description="Dilation of Coronary Artery, One Artery with Drug-eluting Intraluminal Device, Percutaneous Approach",
            billable=True,
        ),
        CodeModel(
            code_set_id="icd10pcs_fy2025_apr",
            code="02703DZ",
            description="Dilation of Coronary Artery, One Artery with Intraluminal Device, Percutaneous Approach",
            billable=True,
        ),
        CodeModel(
            code_set_id="icd10pcs_fy2025_apr",
            code="0DTJ4ZZ",
            description="Resection of Appendix, Percutaneous Endoscopic Approach",
            billable=True,
        ),
    ]
    db.session.add_all(codes)
    db.session.commit()


def test_alembic_migrations_upgrade_and_downgrade(tmp_path):
    """Verify Flask-Migrate migrations upgrade to head and downgrade cleanly."""
    db_file = tmp_path / "migration_test.db"
    migration_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        }
    )
    with migration_app.app_context():
        alembic_upgrade(directory=MIGRATIONS_DIR, revision="head")
        inspector = db.inspect(db.engine)
        tables = set(inspector.get_table_names())
        assert {
            "code_set",
            "code",
            "drg_reference",
            "encounter",
            "note",
            "suggestion",
            "query",
            "final_code",
            "drg_result",
            "audit_sample",
        }.issubset(tables)

        query_cols = {c["name"] for c in inspector.get_columns("query")}
        assert {"sugg_id", "clinician_id", "responded_at"}.issubset(query_cols)

        sugg_cols = {c["name"] for c in inspector.get_columns("suggestion")}
        assert {"coder_id", "decided_at"}.issubset(sugg_cols)

        fc_cols = {c["name"] for c in inspector.get_columns("final_code")}
        assert {"code_set_id", "is_principal"}.issubset(fc_cols)

        drg_cols = {c["name"] for c in inspector.get_columns("drg_result")}
        assert {
            "initial_drg_code",
            "initial_weight",
            "final_weight",
            "eligible_for_audit",
            "finalised_date",
        }.issubset(drg_cols)

        alembic_downgrade(directory=MIGRATIONS_DIR, revision="base")


def test_encounter_and_notes_crud_and_validation(client):
    """Steps 1 & 2: Create/retrieve encounters and add/retrieve clinical notes."""
    # Missing required fields -> 400
    resp = client.post("/api/v1/encounters", json={"patient_ref": "PAT-1"})
    assert resp.status_code == 400

    # Inpatient without discharge_date -> 422
    resp = client.post(
        "/api/v1/encounters",
        json={"patient_ref": "PAT-1", "setting": "inpatient", "dos": "2025-05-12"},
    )
    assert resp.status_code == 422

    # Create valid inpatient encounter
    create_resp = client.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/PAT-2025-2001",
            "setting": "inpatient",
            "admit_date": "2025-05-12",
            "discharge_date": "2025-05-15",
            "dos": "2025-05-12",
            "payer": "Medicare Part A",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.get_json()
    enc_id = created["enc_id"]
    assert created["status"] == "open"
    assert created["notes"] == []

    # List encounters with filter
    list_resp = client.get("/api/v1/encounters?setting=inpatient&status=open")
    assert list_resp.status_code == 200
    assert list_resp.get_json()["count"] == 1

    # Add note with invalid author_role -> 422
    bad_note = client.post(
        f"/api/v1/encounters/{enc_id}/notes",
        json={"author_role": "admin", "text": "Invalid role note."},
    )
    assert bad_note.status_code == 422

    # Add valid clinical note
    note_resp = client.post(
        f"/api/v1/encounters/{enc_id}/notes",
        json={
            "author_role": "physician",
            "text": "Assessment: Pneumonia confirmed on chest X-ray.",
            "signed_at": "2025-05-15T14:20:00Z",
        },
    )
    assert note_resp.status_code == 201
    note = note_resp.get_json()
    assert note["enc_id"] == enc_id
    assert note["author_role"] == "physician"

    # Retrieve notes via dedicated endpoint and via encounter endpoint
    notes_resp = client.get(f"/api/v1/encounters/{enc_id}/notes")
    assert notes_resp.status_code == 200
    assert notes_resp.get_json()["count"] == 1

    enc_resp = client.get(f"/api/v1/encounters/{enc_id}")
    assert enc_resp.status_code == 200
    assert len(enc_resp.get_json()["notes"]) == 1

    # Unknown encounter -> 404
    assert client.get("/api/v1/encounters/does-not-exist").status_code == 404


def test_code_validation_by_dos(client):
    """Step 3: Validate ICD-10-CM and ICD-10-PCS codes based on Date of Service."""
    # Active code sets lookup
    cs_resp = client.get("/api/v1/code-sets?dos=2025-05-12")
    assert cs_resp.status_code == 200
    assert cs_resp.get_json()["count"] == 2

    # Valid dotted ICD-10-CM code on active DOS
    resp = client.post(
        "/api/v1/codes/validate",
        json={"code": "I21.02", "system": "ICD-10-CM", "dos": "2025-05-12"},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["valid"] is True
    assert data["billable"] is True
    assert data["normalized_code"] == "I2102"
    assert data["code_set_id"] == "icd10cm_fy2025_apr"

    # Valid ICD-10-PCS code on active DOS
    pcs_resp = client.post(
        "/api/v1/codes/validate",
        json={"code": "027034Z", "system": "ICD-10-PCS", "dos": "2025-05-12"},
    )
    assert pcs_resp.status_code == 200
    assert pcs_resp.get_json()["valid"] is True

    # Non-billable header code -> valid=False
    header_resp = client.post(
        "/api/v1/codes/validate",
        json={"code": "J18", "type": "dx", "dos": "2025-05-12"},
    )
    assert header_resp.status_code == 200
    assert header_resp.get_json()["valid"] is False
    assert header_resp.get_json()["billable"] is False

    # Out-of-range DOS -> valid=False
    expired_resp = client.post(
        "/api/v1/codes/validate",
        json={"code": "J18.9", "system": "ICD-10-CM", "dos": "2024-01-15"},
    )
    assert expired_resp.status_code == 200
    assert expired_resp.get_json()["valid"] is False
    assert "No active ICD-10-CM code set" in expired_resp.get_json()["reason"]

    # Batch validation using enc_id
    enc = client.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/PAT-2025-2002",
            "setting": "outpatient",
            "dos": "2025-06-01",
        },
    ).get_json()
    batch_resp = client.post(
        "/api/v1/codes/validate",
        json={
            "enc_id": enc["enc_id"],
            "codes": [
                {"code": "J18.9", "type": "dx"},
                {"code": "027034Z", "type": "px"},
                {"code": "ZZZ99", "type": "dx"},
            ],
        },
    )
    assert batch_resp.status_code == 200
    batch_data = batch_resp.get_json()
    assert batch_data["all_valid"] is False
    assert [r["valid"] for r in batch_data["results"]] == [True, True, False]


def test_complete_workflow_through_finalisation(client):
    """Steps 1-9 end-to-end using a single enc_id:
    encounter -> notes -> code validation -> suggest + routing (>=0.80 pending, <0.80 queried)
    -> query response -> suggestion decisions -> finalisation validations & finalise.
    """
    # 1. Create encounter
    enc_resp = client.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/PAT-2025-3001",
            "setting": "inpatient",
            "admit_date": "2025-05-12",
            "discharge_date": "2025-05-15",
            "dos": "2025-05-12",
            "payer": "Medicare Part A",
        },
    )
    assert enc_resp.status_code == 201
    enc_id = enc_resp.get_json()["enc_id"]

    # 2. Add clinical note containing:
    #    - High-confidence affirmed diagnosis in Assessment (>= 0.80 -> pending): J189
    #    - Lower-confidence historical diagnosis in PMH (< 0.80 -> queried): I10
    #    - High-confidence procedure in Procedure section (>= 0.80 -> pending): 027034Z
    note_resp = client.post(
        f"/api/v1/encounters/{enc_id}/notes",
        json={
            "author_role": "physician",
            "text": (
                "Assessment: Pneumonia, unspecified organism confirmed on chest CT.\n"
                "Procedure: Dilation of coronary artery, one artery with drug-eluting "
                "intraluminal device, percutaneous approach.\n"
                "PMH: History of essential hypertension."
            ),
            "signed_at": "2025-05-15T10:00:00Z",
        },
    )
    assert note_resp.status_code == 201
    note_id = note_resp.get_json()["note_id"]

    # 3. Validate candidate codes against encounter DOS
    val_resp = client.post(
        "/api/v1/codes/validate",
        json={
            "enc_id": enc_id,
            "codes": [
                {"code": "J18.9", "type": "dx"},
                {"code": "027034Z", "type": "px"},
            ],
        },
    )
    assert val_resp.status_code == 200
    assert val_resp.get_json()["all_valid"] is True

    # 4 & 5 & 7. Generate suggestions and verify confidence routing
    # Spec: POST /api/v1/encounters/{enc_id}/suggest -> 200 [ suggestions with confidence and evidence ]
    sugg_resp = client.post(f"/api/v1/encounters/{enc_id}/suggest")
    assert sugg_resp.status_code == 200
    sugg_list = sugg_resp.get_json()
    assert isinstance(sugg_list, list)

    enc_after_suggest = client.get(f"/api/v1/encounters/{enc_id}").get_json()
    assert enc_after_suggest["status"] == "queried"

    by_code = {s["code"]: s for s in sugg_list}
    assert "J189" in by_code
    assert "027034Z" in by_code
    assert "I10" in by_code

    # Verify routing thresholds (>= 0.80 -> pending, < 0.80 -> queried)
    assert by_code["J189"]["confidence"] >= 0.80
    assert by_code["J189"]["status"] == "pending"
    assert by_code["J189"]["evidence_note_id"] == note_id
    assert by_code["J189"]["evidence_sentence_no"] >= 1
    assert "pneumonia" in by_code["J189"]["evidence_text"].lower()
    assert by_code["J189"]["query_id"] is None

    assert by_code["027034Z"]["confidence"] >= 0.80
    assert by_code["027034Z"]["status"] == "pending"
    assert by_code["027034Z"]["type"] == "px"

    assert by_code["I10"]["confidence"] < 0.80
    assert by_code["I10"]["status"] == "queried"
    assert by_code["I10"]["query_id"] is not None

    # Verify automatic query was persisted and linked to I10 suggestion
    q_list = client.get(f"/api/v1/encounters/{enc_id}/queries?status=open").get_json()
    assert q_list["count"] == 1
    auto_query = q_list["queries"][0]
    assert auto_query["query_id"] == by_code["I10"]["query_id"]
    assert auto_query["enc_id"] == enc_id
    assert auto_query["sugg_id"] == by_code["I10"]["sugg_id"]
    assert auto_query["status"] == "open"
    assert "I10" in auto_query["options"]
    assert "other" in auto_query["options"]
    assert "clinically undetermined" in auto_query["options"]

    # Calling /suggest a second time returns existing suggestions without duplicating
    sugg_repeat = client.post(f"/api/v1/encounters/{enc_id}/suggest")
    assert sugg_repeat.status_code == 200
    assert len(sugg_repeat.get_json()) == len(sugg_list)

    # Empty sugg_id in URL path (e.g. unresolved Postman variable) returns clear 400 error
    empty_sugg = client.post(
        "/api/v1/suggestions//decision",
        json={"decision": "accept", "coder_id": "CODER-01"},
    )
    assert empty_sugg.status_code == 400
    assert "Missing sugg_id" in empty_sugg.get_json()["error"]

    # Worklist reflects both pending and queried encounters
    wl_pending = client.get("/api/v1/worklist?status=pending").get_json()
    assert any(item["enc_id"] == enc_id and item["open_queries"] == 1 for item in wl_pending)
    wl_queried = client.get("/api/v1/worklist?status=queried").get_json()
    assert any(item["enc_id"] == enc_id and item["suggestion_count"] == 1 for item in wl_queried)

    # Cannot decide a queried suggestion before resolving its query -> 409
    blocked_decision = client.post(
        f"/api/v1/suggestions/{by_code['I10']['sugg_id']}/decision",
        json={"decision": "reject", "coder_id": "CODER-01"},
    )
    assert blocked_decision.status_code == 409

    # Cannot finalise while queries/suggestions remain unresolved -> 422
    blocked_finalise = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"codes": [{"code": "J189", "type": "dx", "poa": "Y"}]},
    )
    assert blocked_finalise.status_code == 422

    # 8. Respond to the open query
    # Spec: POST /api/v1/queries/{query_id}/response -> 200 {status: answered}; 409 if closed/answered
    query_id = auto_query["query_id"]

    # Invalid response option -> 422
    bad_q_resp = client.post(
        f"/api/v1/queries/{query_id}/response",
        json={"response": "NOT_AN_OPTION", "clinician_id": "DR-101"},
    )
    assert bad_q_resp.status_code == 422
    assert "allowed_options" in bad_q_resp.get_json()

    # Valid response -> status='answered' and moves linked suggestion from queried -> pending
    ok_q_resp = client.post(
        f"/api/v1/queries/{query_id}/response",
        json={"response": "clinically undetermined", "clinician_id": "DR-101"},
    )
    assert ok_q_resp.status_code == 200
    q_after = ok_q_resp.get_json()
    assert q_after["status"] == "answered"
    assert q_after["clinician_id"] == "DR-101"
    assert q_after["linked_suggestion_status"] == "pending"

    # Answering an already answered/closed query again -> 409
    dup_q_resp = client.post(
        f"/api/v1/queries/{query_id}/response",
        json={"response": "I10", "clinician_id": "DR-101"},
    )
    assert dup_q_resp.status_code == 409

    # 6. Accept high-confidence suggestions and reject the resolved low-confidence suggestion
    dec_dx = client.post(
        f"/api/v1/suggestions/{by_code['J189']['sugg_id']}/decision",
        json={"decision": "accept", "coder_id": "CODER-01"},
    )
    assert dec_dx.status_code == 200
    assert dec_dx.get_json()["status"] == "accepted"

    dec_px = client.post(
        f"/api/v1/suggestions/{by_code['027034Z']['sugg_id']}/decision",
        json={"decision": "accept", "coder_id": "CODER-01"},
    )
    assert dec_px.status_code == 200
    assert dec_px.get_json()["status"] == "accepted"

    dec_i10 = client.post(
        f"/api/v1/suggestions/{by_code['I10']['sugg_id']}/decision",
        json={"decision": "reject", "coder_id": "CODER-01"},
    )
    assert dec_i10.status_code == 200
    assert dec_i10.get_json()["status"] == "rejected"
    assert dec_i10.get_json()["encounter_status"] == "coded"

    # 9. Finalisation validation error cases
    # 9a. Missing POA on inpatient diagnosis -> 422
    no_poa = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"codes": [{"code": "J189", "type": "dx"}]},
    )
    assert no_poa.status_code == 422
    assert "POA" in no_poa.get_json()["error"]

    # 9b. POA provided on procedure code -> 422
    px_poa = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={
            "codes": [
                {"code": "J189", "type": "dx", "poa": "Y"},
                {"code": "027034Z", "type": "px", "poa": "Y"},
            ]
        },
    )
    assert px_poa.status_code == 422

    # 9c. Multiple principal diagnoses -> 422
    multi_principal = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={
            "codes": [
                {"code": "J189", "type": "dx", "seq": 1, "poa": "Y", "is_principal": True},
                {"code": "I10", "type": "dx", "seq": 2, "poa": "Y", "is_principal": True},
            ]
        },
    )
    assert multi_principal.status_code == 422
    assert "multiple principal" in multi_principal.get_json()["error"].lower()

    # 9d. Procedure sequenced first (no principal dx at seq 1) -> 422
    px_first = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={
            "codes": [
                {"code": "027034Z", "type": "px", "seq": 1},
                {"code": "J189", "type": "dx", "seq": 2, "poa": "Y", "is_principal": True},
            ]
        },
    )
    assert px_first.status_code == 422

    # 9e. Non-billable header code -> 422
    non_billable = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"codes": [{"code": "J18", "type": "dx", "poa": "Y"}]},
    )
    assert non_billable.status_code == 422

    # 9f. Valid finalisation!
    fin_resp = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={
            "codes": [
                {"code": "J18.9", "type": "dx", "seq": 1, "poa": "Y", "is_principal": True},
                {"code": "027034Z", "type": "px", "seq": 2},
            ]
        },
    )
    assert fin_resp.status_code == 200
    fin_data = fin_resp.get_json()
    assert fin_data["status"] == "final"
    assert len(fin_data["final_codes"]) == 2
    assert fin_data["final_codes"][0]["code"] == "J189"
    assert fin_data["final_codes"][0]["is_principal"] is True
    assert fin_data["final_codes"][0]["code_set_id"] == "icd10cm_fy2025_apr"
    assert fin_data["final_codes"][1]["code"] == "027034Z"
    assert fin_data["final_codes"][1]["code_set_id"] == "icd10pcs_fy2025_apr"

    # Re-finalising -> 409
    assert (
        client.post(
            f"/api/v1/encounters/{enc_id}/finalise",
            json={"codes": [{"code": "J189", "type": "dx", "poa": "Y"}]},
        ).status_code
        == 409
    )

    # Full persisted state is retrievable via encounter ID
    full_enc = client.get(f"/api/v1/encounters/{enc_id}").get_json()
    assert full_enc["status"] == "final"
    assert len(full_enc["notes"]) == 1
    assert len(full_enc["suggestions"]) == 3
    assert len(full_enc["queries"]) == 1
    assert len(full_enc["final_codes"]) == 2


def test_manual_query_response_and_outpatient_finalisation(client):
    """Verify manual query creation, open-query finalisation block, answered response, and outpatient POA."""
    enc = client.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/PAT-2025-4001",
            "setting": "outpatient",
            "dos": "2025-05-20",
        },
    ).get_json()
    enc_id = enc["enc_id"]

    # Create manual query (< 2 options -> 422)
    bad_q = client.post(
        f"/api/v1/encounters/{enc_id}/queries",
        json={"question": "Clarify type?", "options": ["J189"]},
    )
    assert bad_q.status_code == 422

    # Create valid manual query
    q_resp = client.post(
        f"/api/v1/encounters/{enc_id}/queries",
        json={
            "question": "Please confirm pneumonia specificity.",
            "options": ["J189", "J181"],
        },
    )
    assert q_resp.status_code == 201
    q_data = q_resp.get_json()
    query_id = q_data["query_id"]
    assert q_data["status"] == "open"
    assert set(q_data["options"]) == {"J189", "J181", "other", "clinically undetermined"}

    # Open query blocks finalisation -> 422
    blocked = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"codes": [{"code": "J189", "type": "dx"}]},
    )
    assert blocked.status_code == 422
    assert "unresolved query" in blocked.get_json()["error"]

    # Clinician answers -> status='answered' (matches API spec)
    ans_resp = client.post(
        f"/api/v1/queries/{query_id}/response",
        json={"response": "J189", "clinician_id": "DR-202"},
    )
    assert ans_resp.status_code == 200
    assert ans_resp.get_json()["status"] == "answered"

    # Optional explicit close also works cleanly
    close_resp = client.post(f"/api/v1/queries/{query_id}/close")
    assert close_resp.status_code == 200
    assert close_resp.get_json()["status"] == "closed"

    # Outpatient encounter finalises cleanly without POA
    fin = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"codes": [{"code": "J189", "type": "dx"}]},
    )
    assert fin.status_code == 200
    assert fin.get_json()["status"] == "final"


def test_drg_reference_import_grouping_and_audit_sampling_workflow(client):
    """Test MS-DRG .txt import, DRG grouping rules, error handling, and upcoding audit sampling."""
    # 1. DRG reference endpoint loads data/ms-drg/fy2025_apr/CMS-1833-F Table 5.txt into DB
    ref_resp = client.get("/api/v1/drg/reference?code=322&dos=2025-05-15")
    assert ref_resp.status_code == 200
    ref_data = ref_resp.get_json()
    assert ref_data["count"] == 1
    assert ref_data["drg_codes"][0]["drg_code"] == "322"
    assert ref_data["drg_codes"][0]["weight"] == 1.763
    assert ref_data["drg_codes"][0]["drg_type"] == "SURG"

    # 2. Create inpatient encounter 1 (I2102 + 027034Z -> DRG 322, weight 1.763; initial 399 weight 1.1447 -> ELIGIBLE)
    enc1 = client.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/PAT-2025-5001",
            "setting": "inpatient",
            "admit_date": "2025-05-12",
            "discharge_date": "2025-05-15",
            "dos": "2025-05-12",
            "payer": "Medicare Part A",
        },
    ).get_json()
    enc1_id = enc1["enc_id"]

    # Attempting DRG grouping before finalisation -> 409
    pre_fin = client.post(f"/api/v1/encounters/{enc1_id}/drg")
    assert pre_fin.status_code == 409

    # Finalise encounter 1
    assert (
        client.post(
            f"/api/v1/encounters/{enc1_id}/finalise",
            json={
                "codes": [
                    {"code": "I21.02", "type": "dx", "seq": 1, "poa": "Y", "is_principal": True},
                    {"code": "027034Z", "type": "px", "seq": 2},
                ]
            },
        ).status_code
        == 200
    )

    # Group encounter 1 with initial_drg_code="399"
    grp1 = client.post(
        f"/api/v1/encounters/{enc1_id}/drg",
        json={"initial_drg_code": "399", "finalised_date": "2025-05-16"},
    )
    assert grp1.status_code == 201
    grp1_data = grp1.get_json()
    assert grp1_data["drg_code"] == "322"
    assert grp1_data["drg_version"] == "FY2025-APR"
    assert grp1_data["initial_drg_code"] == "399"
    assert grp1_data["initial_weight"] == 1.1447
    assert grp1_data["final_weight"] == 1.763
    assert grp1_data["eligible_for_audit"] is True
    assert grp1_data["mdc"] == "05"

    # Duplicate grouping -> 409
    assert client.post(f"/api/v1/encounters/{enc1_id}/drg").status_code == 409

    # Retrieve persisted DRG result via GET /drg and via GET /encounters/{enc_id}
    get_grp1 = client.get(f"/api/v1/encounters/{enc1_id}/drg")
    assert get_grp1.status_code == 200
    assert get_grp1.get_json()["drg_code"] == "322"
    enc1_full = client.get(f"/api/v1/encounters/{enc1_id}").get_json()
    assert enc1_full["drg_result"]["drg_code"] == "322"

    # 3. Create inpatient encounter 2 (K3530 + 0DTJ4ZZ -> DRG 399, weight 1.1447; initial 399 -> NOT eligible)
    enc2 = client.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/PAT-2025-5002",
            "setting": "inpatient",
            "admit_date": "2025-05-18",
            "discharge_date": "2025-05-20",
            "dos": "2025-05-18",
            "payer": "BCBS PPO",
        },
    ).get_json()
    enc2_id = enc2["enc_id"]
    assert (
        client.post(
            f"/api/v1/encounters/{enc2_id}/finalise",
            json={
                "codes": [
                    {"code": "K35.30", "type": "dx", "seq": 1, "poa": "Y", "is_principal": True},
                    {"code": "0DTJ4ZZ", "type": "px", "seq": 2},
                ]
            },
        ).status_code
        == 200
    )
    # Group without initial_drg_code first, then evaluate & save via POST /encounters/{enc_id}/audit
    grp2 = client.post(
        f"/api/v1/encounters/{enc2_id}/drg",
        json={"finalised_date": "2025-05-21"},
    )
    assert grp2.status_code == 201
    assert grp2.get_json()["drg_code"] == "399"
    assert grp2.get_json()["eligible_for_audit"] is None

    audit2 = client.post(
        f"/api/v1/encounters/{enc2_id}/audit",
        json={"initial_drg_code": "399", "save": True},
    )
    assert audit2.status_code == 200
    assert audit2.get_json()["eligible_for_audit"] is False
    assert audit2.get_json()["weight_delta"] == 0.0

    # 4. Outpatient encounter is rejected by DRG grouping -> 422
    out_enc = client.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/PAT-2025-5003",
            "setting": "outpatient",
            "dos": "2025-05-20",
            "discharge_date": "2025-05-20",
        },
    ).get_json()
    assert (
        client.post(
            f"/api/v1/encounters/{out_enc['enc_id']}/finalise",
            json={"codes": [{"code": "J189", "type": "dx"}]},
        ).status_code
        == 200
    )
    out_grp = client.post(f"/api/v1/encounters/{out_enc['enc_id']}/drg")
    assert out_grp.status_code == 422
    assert "only to inpatient" in out_grp.get_json()["error"]

    # 5. Audit eligibility listing (only enc1_id is eligible in May 2025)
    elig_resp = client.get("/api/v1/audit/eligible?year=2025&month=5")
    assert elig_resp.status_code == 200
    elig_data = elig_resp.get_json()
    assert elig_data["total_evaluated"] == 2
    assert elig_data["eligible_count"] == 1
    assert elig_data["eligible_encounters"][0]["enc_id"] == enc1_id

    # Invalid month -> 422
    assert client.get("/api/v1/audit/eligible?year=2025&month=13").status_code == 422

    # 6. Audit sampling with sample_pct=100 selects enc1_id and persists in audit_sample
    sample_resp = client.post(
        "/api/v1/audit/sample",
        json={"year": 2025, "month": 5, "sample_pct": 100, "seed": 42, "persist": True},
    )
    assert sample_resp.status_code == 201
    sample_data = sample_resp.get_json()
    assert sample_data["eligible_count"] == 1
    assert sample_data["selected_count"] == 1
    assert sample_data["selected_enc_ids"] == [enc1_id]
    assert len(sample_data["samples"]) == 1

    # Retrieve persisted audit samples
    history = client.get("/api/v1/audit/samples?year=2025&month=5")
    assert history.status_code == 200
    assert history.get_json()["count"] == 1
    assert history.get_json()["samples"][0]["enc_id"] == enc1_id

    # Invalid sample_pct -> 422
    assert (
        client.post("/api/v1/audit/sample", json={"sample_pct": 150}).status_code == 422
    )


def test_suggest_picks_up_new_clinical_notes_without_duplicates(client):
    """Verify adding a new note and re-running /suggest adds only new suggestions."""
    enc_id = client.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/PAT-2025-6001",
            "setting": "inpatient",
            "admit_date": "2025-05-12",
            "discharge_date": "2025-05-15",
            "dos": "2025-05-12",
        },
    ).get_json()["enc_id"]

    # First note matches only procedure 027034Z
    client.post(
        f"/api/v1/encounters/{enc_id}/notes",
        json={
            "author_role": "physician",
            "text": "Procedure: Dilation of coronary artery, one artery with drug-eluting intraluminal device, percutaneous approach.",
        },
    )
    first_suggs = client.post(f"/api/v1/encounters/{enc_id}/suggest").get_json()
    assert [s["code"] for s in first_suggs] == ["027034Z"]

    # Second note adds diagnosis I2102 -> re-running /suggest adds I2102 without duplicating 027034Z
    client.post(
        f"/api/v1/encounters/{enc_id}/notes",
        json={
            "author_role": "physician",
            "text": "Assessment: ST elevation myocardial infarction involving left anterior descending coronary artery.",
        },
    )
    second_suggs = client.post(f"/api/v1/encounters/{enc_id}/suggest").get_json()
    codes = [s["code"] for s in second_suggs]
    assert sorted(codes) == ["027034Z", "I2102"]
    assert len(codes) == 2


