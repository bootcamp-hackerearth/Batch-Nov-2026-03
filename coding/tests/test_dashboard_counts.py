from datetime import date, datetime
import app
from coding.models import Code, CodeSet, Encounter, Note
from extensions import db


def test_dashboard_counts_and_release_dates(monkeypatch):
    monkeypatch.setattr(app, "DATABASE_URL", "sqlite:///:memory:")
    application = app.create_app()
    with application.app_context():
        db.create_all()
        client = application.test_client()
        url = "/api/v1/dashboard/counts"
        assert client.get(url).get_json() == dict(
            code_sets=0, codes=0, encounters=0, notes=0
        )
        db.session.add(CodeSet(code_set_id="cm", system="ICD-10-CM",
                               version="example", effective_from=date(2025, 4, 1)))
        db.session.add(Encounter(enc_id="E", patient_ref="P", setting="inpatient"))
        db.session.flush()
        for value in ("A", "B"):
            db.session.add(Code(code_set_id="cm", code=value,
                                description="example", billable=True))
        db.session.add(Note(enc_id="E", text="example", author_role="physician",
                            signed_at=datetime(2025, 4, 2)))
        db.session.commit()
        assert client.get(url).get_json() == dict(
            code_sets=1, codes=2, encounters=1, notes=1
        )
        release = client.get("/api/v1/encounters").get_json()["releases"][0]
        assert release["id"] == "cm"
        assert release["start"] == "2025-04-01"
