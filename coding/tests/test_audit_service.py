from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from coding import create_app
from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.audit import AuditRecordModel
from coding.models.drg import (
    DRGCodeSetModel,
    DRGCodeModel,
    DRGRuleModel,
)
from coding.audit.service import (
    capture_initial_drg,
    evaluate_final_drg,
)
from coding.reference.drg_repository import lookup_drg_from_db


@pytest.fixture
def app():

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"
    })

    with app.app_context():

        db.create_all()

        db.session.add(DRGCodeSetModel(
            drg_code_set_id="TEST-DRG",
            version="FY2025_APR",
            effective_from=date(2025, 4, 1),
            effective_to=date(2025, 9, 30),
            source_file="test.txt"
        ))

        db.session.flush()

        db.session.add_all([
            DRGCodeModel(
                drg_code_set_id="TEST-DRG",
                drg_code="399",
                description="Appendix procedures",
                relative_weight=Decimal("1.1238")
            ),
            DRGCodeModel(
                drg_code_set_id="TEST-DRG",
                drg_code="322",
                description="Cardiovascular procedures",
                relative_weight=Decimal("1.8092")
            )
        ])

        db.session.flush()

        db.session.add_all([
            DRGRuleModel(
                drg_code_set_id="TEST-DRG",
                diagnosis_code="K3530",
                procedure_code="0DTJ4ZZ",
                drg_code="399"
            ),
            DRGRuleModel(
                drg_code_set_id="TEST-DRG",
                diagnosis_code="I2102",
                procedure_code="027034Z",
                drg_code="322"
            )
        ])

        db.session.commit()

        yield app

        db.session.remove()
        db.drop_all()


def create_encounter(setting="inpatient"):

    encounter = EncounterModel(
        enc_id=str(uuid4()),
        patient_ref="TEST-PATIENT",
        setting=setting,
        admit_date=date(2025, 5, 12)
        if setting == "inpatient" else None,
        discharge_date=date(2025, 5, 15)
        if setting == "inpatient" else None,
        dos=date(2025, 5, 15)
        if setting == "outpatient" else None,
        payer="TEST",
        status="open"
    )

    db.session.add(encounter)
    db.session.flush()

    return encounter


def suggestions(dx="K3530", px="0DTJ4ZZ"):

    return [
        SimpleNamespace(
            code=dx,
            type="dx",
            confidence=0.85
        ),
        SimpleNamespace(
            code=px,
            type="px",
            confidence=0.85
        )
    ]


def test_initial_drg_capture(app):

    encounter = create_encounter()

    capture_initial_drg(
        encounter, suggestions()
    )

    db.session.commit()

    stored = db.session.get(
        AuditRecordModel, encounter.enc_id
    )

    assert stored.initial_drg_code == "399"
    assert stored.initial_weight == Decimal("1.1238")
    assert stored.status == "pending"
    assert stored.initial_calculated_at is not None


@pytest.mark.parametrize(
    "initial_dx,initial_px,final_dx,final_px,status,delta",
    [
        (
            "K3530", "0DTJ4ZZ",
            "I2102", "027034Z",
            "eligible", Decimal("0.6854")
        ),
        (
            "K3530", "0DTJ4ZZ",
            "K3530", "0DTJ4ZZ",
            "not_eligible", Decimal("0.0000")
        ),
        (
            "I2102", "027034Z",
            "K3530", "0DTJ4ZZ",
            "not_eligible", Decimal("-0.6854")
        )
    ]
)
def test_weight_comparison(
    app, initial_dx, initial_px,
    final_dx, final_px, status, delta
):

    encounter = create_encounter()

    capture_initial_drg(
        encounter,
        suggestions(initial_dx, initial_px)
    )

    db.session.flush()

    encounter.status = "final"

    result = lookup_drg_from_db(
        final_dx, final_px,
        encounter.discharge_date
    )

    audit = evaluate_final_drg(encounter, result)

    db.session.commit()

    assert audit.status == status
    assert audit.weight_delta == delta
    assert audit.evaluated_at is not None


def test_missing_procedure(app):

    encounter = create_encounter()

    audit = capture_initial_drg(
        encounter,
        [
            SimpleNamespace(
                code="K3530",
                type="dx",
                confidence=0.85
            )
        ]
    )

    assert audit.status == "unassessable"


def test_multiple_diagnoses(app):

    encounter = create_encounter()

    audit = capture_initial_drg(
        encounter,
        suggestions() + [
            SimpleNamespace(
                code="K659",
                type="dx",
                confidence=0.85
            )
        ]
    )

    assert audit.status == "unassessable"


def test_unsupported_mapping(app):

    encounter = create_encounter()

    audit = capture_initial_drg(
        encounter,
        suggestions("J189", "0DTJ4ZZ")
    )

    assert audit.status == "unassessable"


def test_outpatient_excluded(app):

    encounter = create_encounter("outpatient")

    assert capture_initial_drg(
        encounter, suggestions()
    ) is None


def test_missing_initial_snapshot(app):

    encounter = create_encounter()
    encounter.status = "final"

    result = lookup_drg_from_db(
        "K3530", "0DTJ4ZZ",
        encounter.discharge_date
    )

    audit = evaluate_final_drg(encounter, result)

    assert audit.status == "unassessable"
    assert audit.final_drg_code == "399"
    assert audit.weight_delta is None


def test_initial_snapshot_preserved(app):

    encounter = create_encounter()

    first = capture_initial_drg(
        encounter, suggestions()
    )

    db.session.flush()

    second = capture_initial_drg(
        encounter,
        suggestions("I2102", "027034Z")
    )

    assert first.initial_drg_code == "399"
    assert second.initial_drg_code == "399"


def test_repeated_evaluation(app):

    encounter = create_encounter()

    capture_initial_drg(encounter, suggestions())

    db.session.flush()

    encounter.status = "final"

    result = lookup_drg_from_db(
        "K3530", "0DTJ4ZZ",
        encounter.discharge_date
    )

    first = evaluate_final_drg(encounter, result)

    db.session.flush()

    original_timestamp = first.evaluated_at

    second = evaluate_final_drg(encounter, result)

    assert second.evaluated_at == original_timestamp
    assert second.status == "not_eligible"


def test_reference_version_mismatch(app):

    encounter = create_encounter()

    capture_initial_drg(encounter, suggestions())

    db.session.flush()

    encounter.status = "final"

    result = {
        "drg_code_set_id": "DIFFERENT-VERSION",
        "drg_code": "322",
        "relative_weight": Decimal("1.8092")
    }

    audit = evaluate_final_drg(encounter, result)

    db.session.flush()

    assert audit.status == "unassessable"
    assert audit.weight_delta is None
    assert audit.drg_code_set_id == "TEST-DRG"


def test_lower_confidence_diagnosis(app):

    encounter = create_encounter()

    audit = capture_initial_drg(
        encounter,
        suggestions() + [
            SimpleNamespace(
                code="K659",
                type="dx",
                confidence=0.666
            )
        ]
    )

    assert audit.status == "pending"
    assert audit.initial_drg_code == "399"


def test_all_diagnoses_below_threshold(app):

    encounter = create_encounter()

    candidates = suggestions()
    candidates[0].confidence = 0.79

    audit = capture_initial_drg(
        encounter, candidates
    )

    assert audit.status == "unassessable"
    assert audit.initial_drg_code is None


def test_confidence_threshold_boundary(app):

    encounter = create_encounter()

    candidates = suggestions()
    candidates[0].confidence = 0.80
    candidates[1].confidence = 0.80

    audit = capture_initial_drg(
        encounter, candidates
    )

    assert audit.status == "pending"
    assert audit.initial_drg_code == "399"


def test_unique_highest_confidence(app):

    encounter = create_encounter()

    candidates = suggestions()
    candidates[0].confidence = 0.95

    candidates.append(
        SimpleNamespace(
            code="K659",
            type="dx",
            confidence=0.85
        )
    )

    audit = capture_initial_drg(
        encounter, candidates
    )

    assert audit.status == "pending"
    assert audit.initial_drg_code == "399"


def test_equal_confidence_procedures(app):

    encounter = create_encounter()

    audit = capture_initial_drg(
        encounter,
        suggestions() + [
            SimpleNamespace(
                code="027034Z",
                type="px",
                confidence=0.85
            )
        ]
    )

    assert audit.status == "unassessable"


def test_low_confidence_procedure(app):

    encounter = create_encounter()

    candidates = suggestions()
    candidates[1].confidence = 0.70

    audit = capture_initial_drg(
        encounter, candidates
    )

    assert audit.status == "unassessable"
    assert audit.initial_drg_code is None
