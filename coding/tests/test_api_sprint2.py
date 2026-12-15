from coding.api import create_app
from coding.api.config import TestingConfig
from coding.api.extensions import db
from coding.api.models import (CodeSetModel, CodeModel, EncounterModel, NoteModel,
                               SuggestionModel, QueryModel, FinalCodeModel, DRGResultModel)
from datetime import date, datetime
from uuid import uuid4


def client():
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
    return app.test_client()


def test_health_and_fhir_document_reference_feed():
    api = client()
    assert api.get('/api/v1/health').status_code == 200
    body = {'resourceType':'DocumentReference','status':'current','subject':{'reference':'Patient/1'},'date':'2026-01-15T12:00:00Z','context':{'period':{'start':'2026-01-15','end':'2026-01-16'}},'content':[{'attachment':{'data':'Tm90ZS4='}}]}
    response = api.post('/api/v1/encounters', json=body)
    assert response.status_code == 201
    assert api.get('/api/v1/encounters/'+response.json['enc_id']).status_code == 200


def test_inpatient_discharge_required_and_invalid_payload():
    api = client()
    assert api.post('/api/v1/encounters', data='{').status_code == 400
    response = api.post('/api/v1/encounters', json={'patient_ref':'Patient/1','setting':'inpatient','dos':'2026-01-15','payer':'demo'})
    assert response.status_code == 422


def test_all_eight_tables_support_related_crud_and_cascade():
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        cs = CodeSetModel(code_set_id="cm2026", system="ICD10CM", version="FY2026", effective_from=date(2025,10,1), effective_to=date(2026,9,30))
        cs.codes.append(CodeModel(code="J189", description="Pneumonia", billable=True))
        e = EncounterModel(enc_id=str(uuid4()), patient_ref="Patient/db-test", setting="inpatient", dos=date(2026,1,15), admit_date=date(2026,1,15), discharge_date=date(2026,1,16), payer="test")
        note = NoteModel(note_id=str(uuid4()), author_role="physician", text="Pneumonia.", signed_at=datetime(2026,1,15,12))
        e.notes.append(note)
        e.suggestions.append(SuggestionModel(sugg_id=str(uuid4()), code="J189", code_set_id="cm2026", type="dx", confidence=0.9, evidence_note=note, evidence_sentence_no=1, evidence_text="Pneumonia.", status="pending"))
        e.queries.append(QueryModel(query_id=str(uuid4()), question="Confirm?", options=["yes","no"], status="open", created_at=datetime(2026,1,15), due_at=datetime(2026,1,17)))
        e.final_codes.append(FinalCodeModel(seq=1, code="J189", type="dx", poa="Y"))
        e.drg_result = DRGResultModel(drg_code="195", drg_version="FY2026", grouped_at=datetime(2026,1,16))
        db.session.add_all([cs, e]); db.session.commit()
        assert CodeSetModel.query.count() == 1
        assert CodeModel.query.count() == 1
        assert EncounterModel.query.count() == 1
        assert NoteModel.query.count() == 1
        assert SuggestionModel.query.count() == 1
        assert QueryModel.query.count() == 1
        assert FinalCodeModel.query.count() == 1
        assert DRGResultModel.query.count() == 1
        db.session.delete(e); db.session.commit()
        assert not any(model.query.count() for model in (EncounterModel, NoteModel, SuggestionModel, QueryModel, FinalCodeModel, DRGResultModel))
