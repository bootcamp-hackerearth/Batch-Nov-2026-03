from datetime import date, datetime

import pytest
from sqlalchemy import text, create_engine
from sqlalchemy.engine import make_url
from os import getenv
from uuid import uuid4
from config import DATABASE_URL

from coding import create_app
from coding.extensions import db
from coding.models.reference import CodeSetModel, CodeModel
from coding.models.encounter import EncounterModel, NoteModel
from coding.models.suggestion import SuggestionModel, QueryModel
from coding.models.audit import AuditRecordModel

import coding.api.suggestions as api


ENC_ID = "TRANSACTION-TEST-001"
NOTE_ID = "TRANSACTION-NOTE-001"
URL = f"/api/v1/encounters/{ENC_ID}/suggest"


@pytest.fixture
def transaction_database_uri():

    if getenv("F02_TEST_MYSQL") != "1":
        yield "sqlite:///:memory:"
        return

    url = make_url(DATABASE_URL)

    assert url.get_backend_name() == "mysql"

    database_name = "f02_test_" + uuid4().hex

    engine = create_engine(url.set(database=None))

    created = False

    try:

        with engine.begin() as connection:

            connection.execute(text(
                f"CREATE DATABASE `{database_name}`"
            ))

        created = True

        yield url.set(database=database_name)

    finally:

        try:

            if created:

                with engine.begin() as connection:

                    connection.execute(text(
                        f"DROP DATABASE `{database_name}`"
                    ))

        finally:

            engine.dispose()


@pytest.fixture
def app(transaction_database_uri):

    application = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": transaction_database_uri
    })

    with application.app_context():

        db.create_all()

        db.session.add(CodeSetModel(
            code_set_id="TEST-CM",
            system="ICD10CM",
            version="FY2025",
            effective_from=date(2025, 1, 1),
            effective_to=date(2025, 12, 31)
        ))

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
                code="I10",
                description="Hypertension",
                billable=True
            ),
            EncounterModel(
                enc_id=ENC_ID,
                patient_ref="SYNTHETIC-TEST-PATIENT",
                setting="inpatient",
                admit_date=date(2025, 5, 12),
                discharge_date=date(2025, 5, 15),
                payer="TEST",
                status="open"
            )
        ])

        db.session.flush()

        db.session.add(NoteModel(
            note_id=NOTE_ID,
            enc_id=ENC_ID,
            author_role="physician",
            text="Pneumonia. Possible hypertension.",
            signed_at=datetime(2025, 5, 15, 10)
        ))

        db.session.commit()

    yield application

    with application.app_context():

        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def synthetic_suggestions(monkeypatch):

    def generate(*args, **kwargs):

        return [
            {
                "enc_id": ENC_ID,
                "code": "J189",
                "code_set_id": "TEST-CM",
                "type": "dx",
                "confidence": 0.95,
                "evidence_note_id": NOTE_ID,
                "evidence_sentence_no": 1,
                "evidence_text": "Pneumonia.",
                "status": "pending"
            },
            {
                "enc_id": ENC_ID,
                "code": "I10",
                "code_set_id": "TEST-CM",
                "type": "dx",
                "confidence": 0.50,
                "evidence_note_id": NOTE_ID,
                "evidence_sentence_no": 2,
                "evidence_text": "Possible hypertension.",
                "status": "pending"
            }
        ]

    monkeypatch.setattr(
        api,
        "generate_rule_candidates",
        lambda **kwargs: []
    )

    monkeypatch.setattr(
        api.CodeSuggestionClassifier,
        "score_candidates",
        lambda self, candidates: candidates
    )

    monkeypatch.setattr(
        api.EvidenceProcessor,
        "generate_suggestions",
        generate
    )


def count_records(model):

    return db.session.execute(
        db.select(db.func.count())
        .select_from(model)
        .where(model.enc_id == ENC_ID)
    ).scalar_one()


def test_f02_transaction_commit(
    app, client, synthetic_suggestions
):

    response = client.post(URL)

    assert response.status_code == 200
    assert len(response.get_json()) == 2

    with app.app_context():

        assert count_records(SuggestionModel) == 2
        assert count_records(QueryModel) == 1
        assert count_records(AuditRecordModel) == 1

        encounter = db.session.get(
            EncounterModel, ENC_ID
        )

        assert encounter.status == "queried"


def test_f02_transaction_rollback(
    app, client, monkeypatch, synthetic_suggestions
):

    original_capture = api.capture_initial_drg
    failure_reached = []

    def force_database_error(encounter, suggestions):

        original_capture(encounter, suggestions)

        db.session.flush()

        # Confirm all changes exist inside the transaction.
        assert count_records(SuggestionModel) == 2
        assert count_records(QueryModel) == 1
        assert count_records(AuditRecordModel) == 1
        assert encounter.status == "queried"

        failure_reached.append(True)

        # Deliberately violate the encounter status constraint.
        db.session.execute(
            text(
                "UPDATE encounter "
                "SET status = 'invalid_status' "
                "WHERE enc_id = :enc_id"
            ),
            {"enc_id": ENC_ID}
        )

    monkeypatch.setattr(
        api,
        "capture_initial_drg",
        force_database_error
    )

    response = client.post(URL)

    assert failure_reached == [True]
    assert response.status_code == 500

    assert response.get_json() == {
        "error": "Database operation failed"
    }

    with app.app_context():

        # Verify that no partial records survived.
        assert count_records(SuggestionModel) == 0
        assert count_records(QueryModel) == 0
        assert count_records(AuditRecordModel) == 0

        encounter = db.session.get(
            EncounterModel, ENC_ID
        )

        assert encounter.status == "open"

        # Original clinical notes must remain unchanged.
        assert count_records(NoteModel) == 1


def test_sql_dml_savepoint(app):

    record_id = "SQL-DML-TEST-001"

    params = {"enc_id": record_id}

    def current_status():

        return db.session.execute(
            text(
                "SELECT status FROM encounter "
                "WHERE enc_id = :enc_id"
            ),
            params
        ).scalar_one_or_none()

    with app.app_context():

        # INSERT
        db.session.execute(
            text(
                "INSERT INTO encounter "
                "(enc_id, patient_ref, setting, dos, payer, status) "
                "VALUES (:enc_id, 'SYNTHETIC-SQL-PATIENT', "
                "'outpatient', '2025-05-15', 'TEST', 'open')"
            ),
            params
        )

        assert current_status() == "open"

        # UPDATE with WHERE
        db.session.execute(
            text(
                "UPDATE encounter SET status = 'suggested' "
                "WHERE enc_id = :enc_id"
            ),
            params
        )

        assert current_status() == "suggested"

        # SAVEPOINT
        db.session.execute(
            text("SAVEPOINT before_delete")
        )

        # DELETE with WHERE
        db.session.execute(
            text(
                "DELETE FROM encounter "
                "WHERE enc_id = :enc_id"
            ),
            params
        )

        assert current_status() is None

        # Rollback only the DELETE operation
        db.session.execute(
            text("ROLLBACK TO SAVEPOINT before_delete")
        )

        assert current_status() == "suggested"

        db.session.execute(
            text("RELEASE SAVEPOINT before_delete")
        )

        # COMMIT remaining changes
        db.session.commit()

        db.session.remove()

        assert current_status() == "suggested"

        # Verify full transaction rollback
        db.session.execute(
            text(
                "DELETE FROM encounter "
                "WHERE enc_id = :enc_id"
            ),
            params
        )

        assert current_status() is None

        db.session.rollback()

        assert current_status() == "suggested"

        # Final DELETE and COMMIT
        db.session.execute(
            text(
                "DELETE FROM encounter "
                "WHERE enc_id = :enc_id"
            ),
            params
        )

        db.session.commit()

        db.session.remove()

        assert current_status() is None

        # Verify unrelated encounter still exists
        assert db.session.get(
            EncounterModel, ENC_ID
        ) is not None
