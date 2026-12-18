"""Sprint 2 REST API tests covering all 8 endpoints, CORS, and T-01 to T-08."""

from __future__ import annotations

import pytest

from app import create_app
from extensions import db


@pytest.fixture
def client():
    app = create_app(
        test_config={
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        }
    )
    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def _create_inpatient_encounter(client, dos="2025-05-12", discharge_date="2025-05-15", note_text=None):
    payload = {
        "patient_ref": "Patient/PAT-TEST-01",
        "setting": "inpatient",
        "admit_date": dos,
        "discharge_date": discharge_date,
        "dos": dos,
        "payer": "Medicare Part A",
        "notes": [
            {
                "author_role": "physician",
                "text": note_text or "Patient presented with chest pain.",
                "signed_at": f"{dos}T10:00:00Z",
            }
        ],
    }
    return client.post("/api/v1/encounters", json=payload)


def test_health_and_cors_headers(client):
    res = client.get("/api/v1/health", headers={"Origin": "http://localhost:5001"})
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok"}
    assert "Access-Control-Allow-Origin" in res.headers


def test_create_encounter_validation_400_and_422(client):
    bad_json = client.post("/api/v1/encounters", data="not-json", content_type="application/json")
    assert bad_json.status_code == 400

    missing_discharge = client.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/PAT-01",
            "setting": "inpatient",
            "dos": "2025-05-12",
            "payer": "Medicare",
        },
    )
    assert missing_discharge.status_code == 422


def test_t03_suggest_and_rollback(client):
    res = _create_inpatient_encounter(
        client,
        dos="2026-01-15",
        discharge_date="2026-01-18",
        note_text="Assessment: Community-acquired pneumonia confirmed on chest imaging.",
    )
    assert res.status_code == 201
    enc_id = res.get_json()["enc_id"]

    # Simulated error triggers rollback (500) and leaves 0 suggestions
    err_res = client.post(f"/api/v1/encounters/{enc_id}/suggest?simulate_error=true")
    assert err_res.status_code == 500

    # Normal suggest succeeds with evidence
    sugg_res = client.post(f"/api/v1/encounters/{enc_id}/suggest")
    assert sugg_res.status_code == 200
    suggestions = sugg_res.get_json()["suggestions"]
    assert len(suggestions) >= 1
    assert all(s["evidence_sentence_no"] >= 1 and s["evidence_text"] for s in suggestions)


def test_worklist_and_decision_409(client):
    enc_id = _create_inpatient_encounter(
        client,
        dos="2025-05-12",
        discharge_date="2025-05-15",
        note_text="Patient presented with chest pain.",
    ).get_json()["enc_id"]

    sugg_res = client.post(f"/api/v1/encounters/{enc_id}/suggest")
    assert sugg_res.status_code == 200
    suggestions = sugg_res.get_json()["suggestions"]
    pending = [s for s in suggestions if s["status"] == "pending"]
    assert pending

    wl_res = client.get("/api/v1/worklist")
    assert wl_res.status_code == 200
    assert any(row["enc_id"] == enc_id for row in wl_res.get_json())

    sugg_id = pending[0]["sugg_id"]
    dec_res = client.post(
        f"/api/v1/suggestions/{sugg_id}/decision",
        json={"decision": "accept", "coder_id": "CODER-1"},
    )
    assert dec_res.status_code == 200
    assert dec_res.get_json()["status"] == "accepted"

    # Re-deciding non-pending suggestion returns 409
    dup_res = client.post(
        f"/api/v1/suggestions/{sugg_id}/decision",
        json={"decision": "reject", "coder_id": "CODER-1"},
    )
    assert dup_res.status_code == 409


def test_t02_query_blocks_finalise_and_t01_t07_t08(client):
    enc_id = _create_inpatient_encounter(
        client, dos="2025-05-12", discharge_date="2025-05-15"
    ).get_json()["enc_id"]

    # Fewer than 2 options -> 422
    bad_q = client.post(
        f"/api/v1/encounters/{enc_id}/queries",
        json={"question": "Confirm?", "options": ["I2102"]},
    )
    assert bad_q.status_code == 422

    # Valid query
    q_res = client.post(
        f"/api/v1/encounters/{enc_id}/queries",
        json={"question": "Confirm vessel?", "options": ["I2102", "I2109"]},
    )
    assert q_res.status_code == 201
    query_id = q_res.get_json()["query_id"]

    # T-02: Open query blocks finalise -> 422
    fin_blocked = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"codes": [{"code": "I2102", "type": "dx", "seq": 1, "poa": "Y"}]},
    )
    assert fin_blocked.status_code == 422

    # Answer and close query
    ans_res = client.post(
        f"/api/v1/queries/{query_id}/response",
        json={"response": "I2102", "clinician_id": "DR-1"},
    )
    assert ans_res.status_code == 200
    assert client.post(f"/api/v1/queries/{query_id}/close").status_code == 200

    # Answering closed query -> 409
    assert (
        client.post(
            f"/api/v1/queries/{query_id}/response",
            json={"response": "I2102"},
        ).status_code
        == 409
    )

    # T-07: Inpatient without POA -> 422
    no_poa = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"codes": [{"code": "I2102", "type": "dx", "seq": 1}]},
    )
    assert no_poa.status_code == 422

    # T-08: Two principal diagnoses -> 422
    two_px = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={
            "codes": [
                {"code": "I2102", "type": "dx", "seq": 1, "poa": "Y"},
                {"code": "I10", "type": "dx", "seq": 1, "poa": "Y"},
            ]
        },
    )
    assert two_px.status_code == 422

    # Group before finalise -> 422
    assert client.post(f"/api/v1/encounters/{enc_id}/group").status_code == 422

    # Valid finalise + group
    fin_ok = client.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={
            "codes": [
                {"code": "I2102", "type": "dx", "seq": 1, "poa": "Y"},
                {"code": "027034Z", "type": "px", "seq": 2},
            ]
        },
    )
    assert fin_ok.status_code == 200
    assert fin_ok.get_json()["status"] == "final"

    grp_ok = client.post(f"/api/v1/encounters/{enc_id}/group")
    assert grp_ok.status_code == 200
    assert grp_ok.get_json()["drg_code"] == "322"

    # Audit sample endpoint
    audit_res = client.get("/api/v1/audit/sample")
    assert audit_res.status_code == 200
    assert audit_res.get_json()["total_grouped"] == 1
