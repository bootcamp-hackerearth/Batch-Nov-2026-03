
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from coding import create_app
from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.audit import AuditRecordModel, AuditRunModel
from coding.audit.monthly import (
    run_monthly_audit,
    AuditSamplingError,
)


@pytest.fixture
def app():

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"
    })

    with app.app_context():

        db.create_all()

        yield app

        db.session.rollback()
        db.session.remove()
        db.drop_all()


def create_record(status="eligible", month=8):

    encounter = EncounterModel(
        enc_id=str(uuid4()),
        patient_ref="AUDIT-TEST",
        setting="inpatient",
        admit_date=date(2025, 5, 12),
        discharge_date=date(2025, 5, 15),
        payer="TEST",
        status="final",
        finalised_at=datetime(2025, month, 15)
    )

    db.session.add(encounter)
    db.session.flush()

    initial_weight = Decimal("1.1238")

    final_weight = (
        Decimal("1.8092")
        if status == "eligible"
        else Decimal("1.1238")
    )

    audit = AuditRecordModel(
        enc_id=encounter.enc_id,
        initial_weight=initial_weight,
        final_weight=final_weight,
        weight_delta=final_weight - initial_weight,
        status=status,
        evaluated_at=(
            None if status == "pending"
            else datetime(2025, month, 16)
        ),
        selected_for_audit=False
    )

    db.session.add(audit)
    db.session.flush()

    return audit


def test_t06_monthly_ten_percent(app):

    records = [
        create_record()
        for _ in range(100)
    ]

    run = run_monthly_audit(2025, 8)

    db.session.commit()

    assert run.eligible_count == 100
    assert run.selected_count == 10

    assert sum(
        record.selected_for_audit
        for record in records
    ) == 10


def test_mixed_eligibility(app):

    eligible = [
        create_record()
        for _ in range(20)
    ]

    ineligible = [
        create_record("not_eligible")
        for _ in range(10)
    ]

    run = run_monthly_audit(2025, 8)

    assert run.eligible_count == 20
    assert run.selected_count == 2

    assert sum(
        record.selected_for_audit
        for record in eligible
    ) == 2

    assert not any(
        record.selected_for_audit
        for record in ineligible
    )


def test_small_sample(app):

    for _ in range(9):
        create_record()

    run = run_monthly_audit(2025, 8)

    assert run.eligible_count == 9
    assert run.selected_count == 0


def test_empty_month(app):

    run = run_monthly_audit(2025, 8)

    assert run.eligible_count == 0
    assert run.selected_count == 0


def test_monthly_filtering(app):

    for _ in range(20):
        create_record(month=8)

    outside_month = [
        create_record(month=9)
        for _ in range(10)
    ]

    run = run_monthly_audit(2025, 8)

    assert run.eligible_count == 20
    assert run.selected_count == 2

    assert not any(
        record.selected_for_audit
        for record in outside_month
    )


def test_incomplete_evaluation(app):

    create_record("pending")

    with pytest.raises(AuditSamplingError):
        run_monthly_audit(2025, 8)

    assert db.session.get(
        AuditRunModel, (2025, 8)
    ) is None


def test_repeated_sampling(app):

    records = [
        create_record()
        for _ in range(20)
    ]

    first = run_monthly_audit(2025, 8)

    db.session.commit()

    original_ids = {
        record.enc_id
        for record in records
        if record.selected_for_audit
    }

    original_timestamp = first.created_at

    second = run_monthly_audit(2025, 8)

    repeated_ids = {
        record.enc_id
        for record in records
        if record.selected_for_audit
    }

    assert original_ids == repeated_ids
    assert second.selected_count == 2
    assert second.created_at == original_timestamp

    assert db.session.query(AuditRunModel).count() == 1


def test_selection_timestamps(app):

    records = [
        create_record()
        for _ in range(20)
    ]

    run_monthly_audit(2025, 8)

    db.session.commit()

    for record in records:

        if record.selected_for_audit:
            assert record.selected_at is not None
        else:
            assert record.selected_at is None


@pytest.mark.parametrize(
    "year,month",
    [
        (2025, 0),
        (2025, 13),
        (0, 8),
        ("2025", 8),
        (2025, "8"),
        (2025, True),
    ]
)
def test_invalid_inputs(app, year, month):

    with pytest.raises(AuditSamplingError):
        run_monthly_audit(year, month)


def test_current_month_rejected(app):

    now = datetime.now(timezone.utc)

    with pytest.raises(AuditSamplingError):
        run_monthly_audit(now.year, now.month)


def test_future_month_rejected(app):

    now = datetime.now(timezone.utc)

    with pytest.raises(AuditSamplingError):
        run_monthly_audit(now.year + 1, 1)
