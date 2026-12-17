"""Sprint 2 API acceptance coverage from the implementation plan."""

from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from flask import Flask
from typing import Any

from coding.api import create_app
from coding.api.settings import TestingConfig
from coding.api.extensions import db
from coding.api.models import (
    CodeModel,
    CodeSetModel,
    DRGResultModel,
    EncounterModel,
    NoteModel,
    QueryModel,
    SuggestionModel,
)


def api_app() -> Any:
    """Create a Flask app with an isolated in-memory database."""
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
    return app


def add_codes(
    app: Flask,
    *,
    start: date = date(2025, 1, 1),
    end: date = date(2026, 12, 31),
    codes: dict[str, list[str]] | None = None,
) -> dict[str, str]:
    """Insert reference codes and return code-set IDs by coding system."""
    codes = codes or {
        "ICD10CM": ["J189", "I10", "I2102", "K3530"],
        "ICD10PCS": ["0BB38ZX", "027034Z", "0DTJ4ZZ"],
    }
    with app.app_context():
        sets = {}
        for system, values in codes.items():
            code_set = CodeSetModel(
                code_set_id=f"{system}-{uuid4()}",
                system=system,
                version="acceptance",
                effective_from=start,
                effective_to=end,
            )
            for code in values:
                code_set.codes.append(
                    CodeModel(code=code, description=code, billable=True)
                )
            db.session.add(code_set)
            sets[system] = code_set
        db.session.commit()
        return {system: code_set.code_set_id for system, code_set in sets.items()}


def create_encounter(
    api: Any,
    *,
    dos: str = "2025-06-01",
    setting: str = "inpatient",
    discharge: str | None = "2025-06-02",
) -> str:
    """Create a minimal encounter through the public JSON API."""
    response = api.post(
        "/api/v1/encounters",
        json={
            "encounter": {
                "patient_ref": f"Patient/{uuid4()}",
                "setting": setting,
                "dos": dos,
                "admit_date": dos,
                "discharge_date": discharge,
                "payer": "acceptance",
            },
            "notes": [{"author_role": "physician", "text": "Pneumonia documented."}],
        },
    )
    assert response.status_code == 201, response.json
    return response.json["enc_id"]


def test_t01_code_set_by_date_through_finalise_api() -> None:
    app = api_app()
    add_codes(
        app, start=date(2025, 10, 1), end=date(2026, 9, 30), codes={"ICD10CM": ["J189"]}
    )
    api = app.test_client()
    valid_id = create_encounter(api, dos="2026-01-15", discharge="2026-01-16")
    valid = api.post(
        f"/api/v1/encounters/{valid_id}/finalise",
        json={"final_codes": [{"code": "J189", "type": "dx", "seq": 1, "poa": "Y"}]},
    )
    assert valid.status_code == 200

    invalid_id = create_encounter(api, dos="2024-01-15", discharge="2024-01-16")
    invalid = api.post(
        f"/api/v1/encounters/{invalid_id}/finalise",
        json={"final_codes": [{"code": "J189", "type": "dx", "seq": 1, "poa": "Y"}]},
    )
    assert invalid.status_code == 422


def test_t02_open_query_blocks_finalise_api() -> None:
    app = api_app()
    add_codes(app)
    api = app.test_client()
    enc_id = create_encounter(api)
    query = api.post(
        f"/api/v1/encounters/{enc_id}/queries",
        json={"question": "Confirm diagnosis", "options": ["yes", "no"]},
    )
    assert query.status_code == 201
    final = api.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"final_codes": [{"code": "J189", "type": "dx", "seq": 1, "poa": "Y"}]},
    )
    assert final.status_code == 422
    assert "query" in final.json["error"].lower()


def test_t03_suggestion_api_returns_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    app = api_app()
    code_set_ids = add_codes(app, codes={"ICD10CM": ["J189"]})
    import coding.reference.load_code_sets as loader
    import coding.suggest.rules as rules

    monkeypatch.setattr(loader, "load_icd10", lambda _path: object())
    monkeypatch.setattr(
        rules,
        "generate_rule_candidates",
        lambda _sentences, _sets, _dos: [
            {
                "code": "J189",
                "code_set_id": code_set_ids["ICD10CM"],
                "system": "ICD10CM",
                "description": "Pneumonia",
                "matched_terms": ["pneumonia"],
                "sentence_number": 1,
                "evidence": "Pneumonia documented.",
            }
        ],
    )
    api = app.test_client()
    enc_id = create_encounter(api, setting="outpatient", discharge=None)
    response = api.post(f"/api/v1/encounters/{enc_id}/suggest")
    assert response.status_code == 200, response.json
    suggestion = response.json["suggestions"][0]
    assert suggestion["evidence_sentence_no"] == 1
    assert suggestion["evidence_text"]


def test_t04_escalation_requires_open_and_overdue_query() -> None:
    app = api_app()
    api = app.test_client()
    enc_id = create_encounter(api)
    created = api.post(
        f"/api/v1/encounters/{enc_id}/queries",
        json={"question": "Confirm diagnosis", "options": ["yes", "no"]},
    )
    query_id = created.json["query_id"]
    early = api.post(f"/api/v1/queries/{query_id}/escalate")
    assert early.status_code == 409

    with app.app_context():
        query = db.session.get(QueryModel, query_id)
        assert query is not None
        query.due_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
            seconds=1
        )
        db.session.commit()
    escalated = api.post(f"/api/v1/queries/{query_id}/escalate")
    assert escalated.status_code == 200
    assert escalated.json["advisor_notified"] is True
    assert api.post(f"/api/v1/queries/{query_id}/escalate").status_code == 409
    assert (
        api.post(
            f"/api/v1/queries/{query_id}/response", json={"response": "yes"}
        ).status_code
        == 200
    )
    assert api.post(f"/api/v1/queries/{query_id}/close").status_code == 200
    assert api.post(f"/api/v1/queries/{query_id}/escalate").status_code == 409


def test_t06_audit_endpoint_selects_ten_percent_of_100_eligible_encounters() -> None:
    app = api_app()
    code_sets = add_codes(
        app,
        start=date(2025, 4, 1),
        end=date(2025, 9, 30),
        codes={
            "ICD10CM": ["K3530"],
            "ICD10PCS": ["0DTJ4ZZ"],
        },
    )
    with app.app_context():
        cm = db.session.get(CodeSetModel, code_sets["ICD10CM"])
        pcs = db.session.get(CodeSetModel, code_sets["ICD10PCS"])
        assert cm is not None and pcs is not None
        for index in range(100):
            enc = EncounterModel(
                enc_id=str(uuid4()),
                patient_ref=f"Patient/audit-{index}",
                setting="inpatient",
                dos=date(2025, 5, 1),
                discharge_date=date(2025, 5, 2),
                payer="acceptance",
                status="grouped",
            )
            note = NoteModel(
                note_id=str(uuid4()),
                author_role="physician",
                text="Audit case.",
                signed_at=datetime(2025, 5, 1, 12),
            )
            enc.notes.append(note)
            enc.suggestions.extend(
                [
                    SuggestionModel(
                        sugg_id=str(uuid4()),
                        code="K3530",
                        code_set_id=cm.code_set_id,
                        type="dx",
                        confidence=0.9,
                        evidence_note=note,
                        evidence_sentence_no=1,
                        evidence_text="Initial diagnosis.",
                        status="accepted",
                    ),
                    SuggestionModel(
                        sugg_id=str(uuid4()),
                        code="0DTJ4ZZ",
                        code_set_id=pcs.code_set_id,
                        type="px",
                        confidence=0.9,
                        evidence_note=note,
                        evidence_sentence_no=1,
                        evidence_text="Initial procedure.",
                        status="accepted",
                    ),
                ]
            )
            enc.drg_result = DRGResultModel(
                drg_code="322",
                drg_version="FY2025-APR",
                grouped_at=datetime(2025, 5, 2, 12),
            )
            db.session.add(enc)
        db.session.commit()
    response = app.test_client().get("/api/v1/audit/sample")
    assert response.status_code == 200
    selected = response.json["encounters"]
    assert len(selected) == 10
    assert len(set(selected)) == 10


def test_t07_missing_poa_returns_422_from_api() -> None:
    app = api_app()
    add_codes(app, codes={"ICD10CM": ["J189"]})
    api = app.test_client()
    enc_id = create_encounter(api)
    response = api.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={"final_codes": [{"code": "J189", "type": "dx", "seq": 1}]},
    )
    assert response.status_code == 422


def test_t08_two_principal_diagnoses_returns_422_from_api() -> None:
    app = api_app()
    add_codes(app, codes={"ICD10CM": ["J189", "I10"]})
    api = app.test_client()
    enc_id = create_encounter(api)
    response = api.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={
            "final_codes": [
                {"code": "J189", "type": "dx", "seq": 1, "poa": "Y"},
                {"code": "I10", "type": "dx", "seq": 1, "poa": "Y"},
            ]
        },
    )
    assert response.status_code == 422
    assert "principal" in response.json["error"].lower()


def test_crud_cors_and_rollback_api_acceptance(monkeypatch: pytest.MonkeyPatch) -> None:
    app = api_app()
    code_sets = add_codes(app, codes={"ICD10CM": ["J189"]})
    api = app.test_client()
    assert (
        api.post(
            "/api/v1/encounters", data="{", content_type="application/json"
        ).status_code
        == 400
    )
    body = {
        "encounter": {
            "enc_id": "a3f8c210-4b9e-4d1a-8f3c-102938475601",
            "patient_ref": "Patient/duplicate",
            "setting": "outpatient",
            "date_of_service": "2025-06-01",
            "payer": "acceptance",
        },
        "notes": [{"author_role": "physician", "text": "Pneumonia documented."}],
    }
    assert api.post("/api/v1/encounters", json=body).status_code == 201
    assert api.post("/api/v1/encounters", json=body).status_code == 409
    cors = api.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5001",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors.headers.get("Access-Control-Allow-Origin") == "http://localhost:5001"

    import coding.reference.load_code_sets as loader
    import coding.suggest.rules as rules

    monkeypatch.setattr(loader, "load_icd10", lambda _path: object())
    monkeypatch.setattr(
        rules,
        "generate_rule_candidates",
        lambda *_args: [
            {
                "code": "J189",
                "code_set_id": code_sets["ICD10CM"],
                "system": "ICD10CM",
                "description": "Pneumonia",
                "matched_terms": ["pneumonia"],
                "sentence_number": 1,
                "evidence": "Pneumonia documented.",
            }
        ],
    )
    response = api.post(
        "/api/v1/encounters/a3f8c210-4b9e-4d1a-8f3c-102938475601/suggest?simulate_error=true"
    )
    assert response.status_code == 500
    with app.app_context():
        assert SuggestionModel.query.count() == 0
        assert QueryModel.query.count() == 0


def test_query_close_does_not_mark_pending_suggestions_coded() -> None:
    app = api_app()
    code_sets = add_codes(app, codes={"ICD10CM": ["J189"]})
    with app.app_context():
        code_set = db.session.get(CodeSetModel, code_sets["ICD10CM"])
        assert code_set is not None
        enc = EncounterModel(
            enc_id=str(uuid4()),
            patient_ref="Patient/status",
            setting="outpatient",
            dos=date(2025, 6, 1),
            payer="acceptance",
            status="queried",
        )
        note = NoteModel(
            note_id=str(uuid4()),
            author_role="physician",
            text="Pneumonia.",
            signed_at=datetime(2025, 6, 1, 12),
        )
        enc.notes.append(note)
        enc.suggestions.append(
            SuggestionModel(
                sugg_id=str(uuid4()),
                code="J189",
                code_set_id=code_set.code_set_id,
                type="dx",
                confidence=0.9,
                evidence_note=note,
                evidence_sentence_no=1,
                evidence_text="Pneumonia.",
                status="pending",
            )
        )
        db.session.add(enc)
        db.session.commit()
        enc_id = enc.enc_id
    api = app.test_client()
    created = api.post(
        f"/api/v1/encounters/{enc_id}/queries",
        json={"question": "Confirm diagnosis", "options": ["yes", "no"]},
    )
    query_id = created.json["query_id"]
    assert (
        api.post(
            f"/api/v1/queries/{query_id}/response", json={"response": "yes"}
        ).status_code
        == 200
    )
    assert api.post(f"/api/v1/queries/{query_id}/close").status_code == 200
    encounter = api.get(f"/api/v1/encounters/{enc_id}").json
    assert encounter["status"] == "suggested"


def test_t05_drg_known_case_through_group_api() -> None:
    app = api_app()
    add_codes(
        app,
        start=date(2025, 4, 1),
        end=date(2025, 9, 30),
        codes={
            "ICD10CM": ["I2102"],
            "ICD10PCS": ["027034Z"],
        },
    )
    api = app.test_client()
    enc_id = create_encounter(api, dos="2025-05-12", discharge="2025-05-15")
    final = api.post(
        f"/api/v1/encounters/{enc_id}/finalise",
        json={
            "final_codes": [
                {"code": "I2102", "type": "dx", "seq": 1, "poa": "Y"},
                {"code": "027034Z", "type": "px", "seq": 2},
            ]
        },
    )
    assert final.status_code == 200
    grouped = api.post(
        f"/api/v1/encounters/{enc_id}/group",
        json={
            "age": 65,
            "sex": 2,
            "discharge_status": 1,
        },
    )
    assert grouped.status_code == 200
    assert grouped.json["drg_code"] == "322"


def test_clarification_resolves_suggestion_to_coder_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = api_app()
    code_sets = add_codes(app, codes={"ICD10CM": ["J189"]})
    import coding.reference.load_code_sets as loader
    import coding.suggest.rules as rules
    import coding.suggest.classifier as classifier

    monkeypatch.setattr(loader, "load_icd10", lambda _path: object())
    monkeypatch.setattr(
        rules,
        "generate_rule_candidates",
        lambda *_args: [
            {
                "code": "J189",
                "code_set_id": code_sets["ICD10CM"],
                "system": "ICD10CM",
                "description": "Pneumonia",
                "matched_terms": ["pneumonia"],
                "sentence_number": 1,
                "evidence": "Pneumonia documented.",
                "confidence": 0.5,
            }
        ],
    )
    monkeypatch.setattr(
        classifier,
        "CodeSuggestionClassifier",
        lambda: type(
            "LowConfidenceClassifier",
            (),
            {"score_candidates": staticmethod(lambda rows: rows)},
        )(),
    )
    api = app.test_client()
    enc_id = create_encounter(api, setting="outpatient", discharge=None)
    generated = api.post(f"/api/v1/encounters/{enc_id}/suggest")
    assert generated.status_code == 200
    suggestion = generated.json["suggestions"][0]
    query = generated.json["queries"][0]
    assert query["sugg_id"] == suggestion["sugg_id"]
    with app.app_context():
        persisted_suggestion = db.session.get(SuggestionModel, suggestion["sugg_id"])
        persisted_query = db.session.get(QueryModel, query["query_id"])
        assert persisted_suggestion is not None
        assert persisted_query is not None
        assert persisted_query.sugg_id == persisted_suggestion.sugg_id
    assert api.get(f"/api/v1/encounters/{enc_id}").json["status"] == "queried"

    answered = api.post(
        f"/api/v1/queries/{query['query_id']}/response", json={"response": "confirmed"}
    )
    assert answered.status_code == 200
    closed = api.post(f"/api/v1/queries/{query['query_id']}/close")
    assert closed.status_code == 200
    assert api.get(f"/api/v1/encounters/{enc_id}").json["status"] == "suggested"
    decision = api.post(
        f"/api/v1/suggestions/{suggestion['sugg_id']}/decision",
        json={
            "decision": "accepted",
            "coder_id": "acceptance-coder",
        },
    )
    assert decision.status_code == 200
    assert api.get(f"/api/v1/encounters/{enc_id}").json["status"] == "coded"
