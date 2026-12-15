from coding.api import create_app
from coding.api.config import TestingConfig
from coding.api.extensions import db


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
