"""Acceptance tests for the Sprint 2 Flask API."""

from typing import Any

from coding.api import create_app
from coding.api.settings import TestingConfig
from coding.api.extensions import db
from coding.api.models import (
    CodeSetModel,
    CodeModel,
    EncounterModel,
    NoteModel,
    SuggestionModel,
    QueryModel,
    FinalCodeModel,
    DRGResultModel,
)
from datetime import date, datetime
import json
from pathlib import Path
from uuid import uuid4


def client() -> Any:
    """Create a test client backed by a fresh in-memory database."""
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
    return app.test_client()


def test_health_and_direct_patient_json_feed() -> None:
    api = client()
    assert api.get("/api/v1/health").status_code == 200
    body: Any = {
        "encounter": {
            "enc_id": "a3f8c210-4b9e-4d1a-8f3c-102938475601",
            "patient_ref": "Patient/PAT-2025-1001",
            "setting": "inpatient",
            "admit_date": "2025-05-12",
            "discharge_date": "2025-05-15",
            "date_of_service": "2025-05-12",
            "payer": "Medicare Part A",
        },
        "notes": [
            {
                "note_id": "11a1b2c3-d4e5-4f60-8a7b-102938475611",
                "author_role": "physician",
                "text": "STEMI left anterior descending coronary artery.",
                "signed_at": "2025-05-15T14:20:00Z",
            }
        ],
    }
    response = api.post("/api/v1/encounters", json=body)
    assert response.status_code == 201
    assert response.json["enc_id"] == body["encounter"]["enc_id"]
    assert api.get("/api/v1/encounters/" + response.json["enc_id"]).status_code == 200


def test_direct_patient_json_supports_top_level_encounter() -> None:
    api = client()
    response = api.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/direct",
            "setting": "outpatient",
            "dos": "2025-09-09",
            "payer": "Demo payer",
            "notes": [
                {"author_role": "physician", "text": "Solitary pulmonary nodule."}
            ],
        },
    )
    assert response.status_code == 201


def test_pod3_fy2025_apr_patient_fixtures_match_expected_codes_and_drgs() -> None:
    app = create_app(TestingConfig)
    fixtures = json.loads(Path("data/demo_encounters.json").read_text(encoding="utf-8"))
    with app.app_context():
        db.create_all()
        starts, ends = date(2025, 4, 1), date(2025, 9, 30)
        for system, key in (("ICD10CM", "icd10cm"), ("ICD10PCS", "icd10pcs")):
            cs = CodeSetModel(
                code_set_id=f"demo-{key}",
                system=system,
                version="FY2025-APR",
                effective_from=starts,
                effective_to=ends,
            )
            for fixture in fixtures:
                code = fixture["expected_codes"][key]
                cs.codes.append(CodeModel(code=code, description=code, billable=True))
            db.session.add(cs)
        db.session.commit()

    api = app.test_client()
    for fixture in fixtures:
        encounter = fixture["encounter"]
        payload = {"encounter": encounter, "notes": fixture["notes"]}
        for note in payload["notes"]:
            note["enc_id"] = encounter["enc_id"]
        created = api.post("/api/v1/encounters", json=payload)
        assert created.status_code == 201, created.json
        assert created.json["enc_id"] == encounter["enc_id"]
        final_codes = [
            {
                "code": fixture["expected_codes"]["icd10cm"],
                "type": "dx",
                "seq": 1,
                **({"poa": "Y"} if encounter["setting"] == "inpatient" else {}),
            },
            {"code": fixture["expected_codes"]["icd10pcs"], "type": "px", "seq": 2},
        ]
        finalised = api.post(
            f"/api/v1/encounters/{encounter['enc_id']}/finalise",
            json={"final_codes": final_codes},
        )
        assert finalised.status_code == 200, finalised.json
        grouped = api.post(
            f"/api/v1/encounters/{encounter['enc_id']}/group",
            json={"age": 65, "sex": 2, "discharge_status": 1},
        )
        if encounter["setting"] == "outpatient":
            assert grouped.status_code == 422
        else:
            assert grouped.status_code == 200, grouped.json
            assert grouped.json["drg_code"] == fixture["expected_drg"]["ms_drg"]


def test_api_finalise_group_and_audit_demo_case() -> None:
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        starts, ends = date(2025, 4, 1), date(2025, 9, 30)
        cm = CodeSetModel(
            code_set_id="cm-demo",
            system="ICD10CM",
            version="FY2025-APR",
            effective_from=starts,
            effective_to=ends,
        )
        cm.codes.append(CodeModel(code="J189", description="Pneumonia", billable=True))
        pcs = CodeSetModel(
            code_set_id="pcs-demo",
            system="ICD10PCS",
            version="FY2025-APR",
            effective_from=starts,
            effective_to=ends,
        )
        pcs.codes.append(
            CodeModel(code="0BB38ZX", description="Bronchoscopy", billable=True)
        )
        encounter = EncounterModel(
            enc_id=str(uuid4()),
            patient_ref="Patient/demo",
            setting="inpatient",
            admit_date=date(2025, 6, 5),
            discharge_date=date(2025, 6, 6),
            dos=date(2025, 6, 5),
            payer="demo",
            status="coded",
        )
        db.session.add_all([cm, pcs, encounter])
        db.session.commit()
        enc_id = encounter.enc_id
    api = app.test_client()
    finalised = api.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={
            "final_codes": [
                {"code": "J189", "type": "dx", "seq": 1, "poa": "Y"},
                {"code": "0BB38ZX", "type": "px", "seq": 2},
            ]
        },
    )
    assert finalised.status_code == 200
    grouped = api.post(f"/api/v1/encounters/{enc_id}/group")
    assert grouped.status_code == 200
    assert grouped.json["drg_code"] == "195"
    assert api.get("/api/v1/audit/sample").status_code == 200


def test_inpatient_discharge_required_and_invalid_payload() -> None:
    api = client()
    assert api.post("/api/v1/encounters", data="{").status_code == 400
    response = api.post(
        "/api/v1/encounters",
        json={
            "patient_ref": "Patient/1",
            "setting": "inpatient",
            "dos": "2026-01-15",
            "payer": "demo",
        },
    )
    assert response.status_code == 422


def test_queried_suggestion_blocks_api_finalisation() -> None:
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        cs = CodeSetModel(
            code_set_id="cm-final",
            system="ICD10CM",
            version="FY2026",
            effective_from=date(2025, 10, 1),
            effective_to=date(2026, 9, 30),
        )
        cs.codes.append(CodeModel(code="J189", description="Pneumonia", billable=True))
        encounter = EncounterModel(
            enc_id=str(uuid4()),
            patient_ref="Patient/final",
            setting="outpatient",
            dos=date(2026, 1, 15),
            payer="test",
        )
        note = NoteModel(
            note_id=str(uuid4()),
            author_role="physician",
            text="Pneumonia.",
            signed_at=datetime(2026, 1, 15, 12),
        )
        encounter.notes.append(note)
        encounter.suggestions.append(
            SuggestionModel(
                sugg_id=str(uuid4()),
                code="J189",
                code_set_id=cs.code_set_id,
                type="dx",
                confidence=0.5,
                evidence_note=note,
                evidence_sentence_no=1,
                evidence_text="Pneumonia.",
                status="queried",
            )
        )
        db.session.add_all([cs, encounter])
        db.session.commit()
        enc_id = encounter.enc_id
    response = app.test_client().post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"final_codes": [{"code": "J189", "type": "dx", "seq": 1}]},
    )
    assert response.status_code == 422
    assert "suggestion" in response.json["error"]


def test_all_eight_tables_support_related_crud_and_cascade() -> None:
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        cs = CodeSetModel(
            code_set_id="cm2026",
            system="ICD10CM",
            version="FY2026",
            effective_from=date(2025, 10, 1),
            effective_to=date(2026, 9, 30),
        )
        cs.codes.append(CodeModel(code="J189", description="Pneumonia", billable=True))
        e = EncounterModel(
            enc_id=str(uuid4()),
            patient_ref="Patient/db-test",
            setting="inpatient",
            dos=date(2026, 1, 15),
            admit_date=date(2026, 1, 15),
            discharge_date=date(2026, 1, 16),
            payer="test",
        )
        note = NoteModel(
            note_id=str(uuid4()),
            author_role="physician",
            text="Pneumonia.",
            signed_at=datetime(2026, 1, 15, 12),
        )
        e.notes.append(note)
        e.suggestions.append(
            SuggestionModel(
                sugg_id=str(uuid4()),
                code="J189",
                code_set_id="cm2026",
                type="dx",
                confidence=0.9,
                evidence_note=note,
                evidence_sentence_no=1,
                evidence_text="Pneumonia.",
                status="pending",
            )
        )
        e.queries.append(
            QueryModel(
                query_id=str(uuid4()),
                question="Confirm?",
                options=["yes", "no"],
                status="open",
                created_at=datetime(2026, 1, 15),
                due_at=datetime(2026, 1, 17),
            )
        )
        e.final_codes.append(FinalCodeModel(seq=1, code="J189", type="dx", poa="Y"))
        e.drg_result = DRGResultModel(
            drg_code="195", drg_version="FY2026", grouped_at=datetime(2026, 1, 16)
        )
        db.session.add_all([cs, e])
        db.session.commit()
        assert CodeSetModel.query.count() == 1
        assert CodeModel.query.count() == 1
        assert EncounterModel.query.count() == 1
        assert NoteModel.query.count() == 1
        assert SuggestionModel.query.count() == 1
        assert QueryModel.query.count() == 1
        assert FinalCodeModel.query.count() == 1
        assert DRGResultModel.query.count() == 1
        db.session.delete(e)
        db.session.commit()
        assert not any(
            model.query.count()
            for model in (
                EncounterModel,
                NoteModel,
                SuggestionModel,
                QueryModel,
                FinalCodeModel,
                DRGResultModel,
            )
        )


def test_reset_db_cli_clears_all_eight_tables() -> None:
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        cs = CodeSetModel(
            code_set_id="reset-cs",
            system="ICD10CM",
            version="test",
            effective_from=date(2025, 1, 1),
            effective_to=date(2025, 12, 31),
        )
        cs.codes.append(CodeModel(code="J189", description="Pneumonia", billable=True))
        encounter = EncounterModel(
            enc_id=str(uuid4()),
            patient_ref="Patient/reset",
            setting="inpatient",
            dos=date(2025, 6, 1),
            discharge_date=date(2025, 6, 2),
            payer="test",
        )
        note = NoteModel(
            note_id=str(uuid4()),
            author_role="physician",
            text="Pneumonia.",
            signed_at=datetime(2025, 6, 1, 12),
        )
        encounter.notes.append(note)
        encounter.suggestions.append(
            SuggestionModel(
                sugg_id=str(uuid4()),
                code="J189",
                code_set_id=cs.code_set_id,
                type="dx",
                confidence=0.9,
                evidence_note=note,
                evidence_sentence_no=1,
                evidence_text="Pneumonia.",
            )
        )
        encounter.queries.append(
            QueryModel(
                query_id=str(uuid4()),
                question="Confirm?",
                options=["yes", "no"],
                created_at=datetime(2025, 6, 1),
                due_at=datetime(2025, 6, 3),
            )
        )
        encounter.final_codes.append(
            FinalCodeModel(seq=1, code="J189", type="dx", poa="Y")
        )
        encounter.drg_result = DRGResultModel(
            drg_code="195", drg_version="FY2025-APR", grouped_at=datetime(2025, 6, 2)
        )
        db.session.add_all([cs, encounter])
        db.session.commit()

    result = app.test_cli_runner().invoke(args=["reset-db", "--yes"])
    assert result.exit_code == 0, result.output
    with app.app_context():
        assert all(
            model.query.count() == 0
            for model in (
                CodeSetModel,
                CodeModel,
                EncounterModel,
                NoteModel,
                SuggestionModel,
                QueryModel,
                FinalCodeModel,
                DRGResultModel,
            )
        )
