
from datetime import date
from decimal import Decimal

import pytest

from coding import create_app
from coding.extensions import db

from coding.models.drg import (
    DRGCodeSetModel,
    DRGCodeModel,
    DRGRuleModel,
)

from coding.reference.drg_repository import (
    DRGLookupError,
    get_active_drg_code_set,
    lookup_drg_from_db,
    get_drg_weight,
)


VALID_DATE = date(2025, 5, 15)


@pytest.fixture
def app():

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
    })

    with app.app_context():

        db.create_all()

        db.session.add_all([
            DRGCodeSetModel(
                drg_code_set_id="TEST-FY2025",
                version="FY2025_APR",
                effective_from=date(2025, 4, 1),
                effective_to=date(2025, 9, 30),
                source_file="synthetic_test.txt"
            ),
            DRGCodeSetModel(
                drg_code_set_id="TEST-FY2026",
                version="FY2026_OCT",
                effective_from=date(2025, 10, 1),
                effective_to=date(2026, 3, 31),
                source_file="synthetic_test.txt"
            ),
        ])

        db.session.flush()

        weights = {
            "322": "1.8092",
            "399": "1.1238",
            "470": "1.8855",
            "033": "1.5955",
        }

        for code, weight in weights.items():

            db.session.add(
                DRGCodeModel(
                    drg_code_set_id="TEST-FY2025",
                    drg_code=code,
                    description=f"Test DRG {code}",
                    relative_weight=Decimal(weight)
                )
            )

        db.session.add_all([
            DRGCodeModel(
                drg_code_set_id="TEST-FY2026",
                drg_code="322",
                description="Test DRG 322",
                relative_weight=Decimal("1.7630")
            ),
            DRGCodeModel(
                drg_code_set_id="TEST-FY2025",
                drg_code="999",
                description="Test DRG without weight",
                relative_weight=None
            ),
        ])

        db.session.flush()

        rules = [
            ("I2102", "027034Z", "322"),
            ("K3530", "0DTJ4ZZ", "399"),
            ("M1711", "0SRC0J9", "470"),
            ("G911", "00160J6", "033"),
        ]

        for diagnosis, procedure, drg in rules:

            db.session.add(
                DRGRuleModel(
                    drg_code_set_id="TEST-FY2025",
                    diagnosis_code=diagnosis,
                    procedure_code=procedure,
                    drg_code=drg
                )
            )

        db.session.commit()

        yield app

        db.session.remove()
        db.drop_all()


@pytest.mark.parametrize(
    "diagnosis, procedure, drg, weight",
    [
        ("I2102", "027034Z", "322", "1.8092"),
        ("K3530", "0DTJ4ZZ", "399", "1.1238"),
        ("M1711", "0SRC0J9", "470", "1.8855"),
        ("G911", "00160J6", "033", "1.5955"),
    ]
)
def test_valid_drg_lookup(
    app, diagnosis, procedure, drg, weight
):

    result = lookup_drg_from_db(
        diagnosis, procedure, VALID_DATE
    )

    assert result["drg_code"] == drg
    assert result["drg_version"] == "FY2025_APR"
    assert result["relative_weight"] == Decimal(weight)


def test_code_normalization(app):

    result = lookup_drg_from_db(
        " I21.02 ",
        "027034z",
        VALID_DATE
    )

    assert result["drg_code"] == "322"


@pytest.mark.parametrize(
    "discharge_date, expected_version",
    [
        (date(2025, 4, 1), "FY2025_APR"),
        (date(2025, 9, 30), "FY2025_APR"),
        (date(2025, 10, 1), "FY2026_OCT"),
        (date(2026, 3, 31), "FY2026_OCT"),
    ]
)
def test_reference_date_boundaries(
    app, discharge_date, expected_version
):

    result = get_active_drg_code_set(discharge_date)

    assert result.version == expected_version


def test_version_specific_weights(app):

    assert get_drg_weight(
        "322", date(2025, 9, 30)
    ) == Decimal("1.8092")

    assert get_drg_weight(
        "322", date(2025, 10, 1)
    ) == Decimal("1.7630")


@pytest.mark.parametrize(
    "diagnosis, procedure",
    [
        ("INVALID", "027034Z"),
        ("I2102", "INVALID"),
        ("", "027034Z"),
        ("I2102", ""),
        (None, "027034Z"),
        ("I2102", None),
        ("I2102", "0DTJ4ZZ"),
        ("   ", "027034Z"),
    ]
)
def test_invalid_grouping_inputs(
    app, diagnosis, procedure
):

    with pytest.raises(DRGLookupError):

        lookup_drg_from_db(
            diagnosis, procedure, VALID_DATE
        )


@pytest.mark.parametrize(
    "discharge_date",
    [
        None,
        "2025-05-15",
        date(2024, 5, 15),
        date(2026, 4, 1),
    ]
)
def test_invalid_discharge_date(
    app, discharge_date
):

    with pytest.raises(DRGLookupError):

        get_active_drg_code_set(discharge_date)


def test_unavailable_version_rule(app):

    with pytest.raises(
        DRGLookupError,
        match="No matching DRG grouping rule"
    ):

        lookup_drg_from_db(
            "I2102",
            "027034Z",
            date(2025, 10, 15)
        )


@pytest.mark.parametrize(
    "drg_code",
    ["ABC", "", None, "1234", "-1"]
)
def test_invalid_drg_format(app, drg_code):

    with pytest.raises(DRGLookupError):

        get_drg_weight(drg_code, VALID_DATE)


def test_unknown_drg_code(app):

    with pytest.raises(
        DRGLookupError,
        match="not found"
    ):

        get_drg_weight("888", VALID_DATE)


def test_missing_relative_weight(app):

    with pytest.raises(
        DRGLookupError,
        match="Relative weight unavailable"
    ):

        get_drg_weight("999", VALID_DATE)


def test_drg_code_normalization(app):

    assert get_drg_weight(
        "33", VALID_DATE
    ) == Decimal("1.5955")


def test_overlapping_reference_periods(app):

    db.session.add(
        DRGCodeSetModel(
            drg_code_set_id="TEST-OVERLAP",
            version="OVERLAPPING",
            effective_from=date(2025, 5, 1),
            effective_to=date(2025, 6, 30),
            source_file="synthetic_overlap.txt"
        )
    )

    db.session.commit()

    with pytest.raises(
        DRGLookupError,
        match="Multiple DRG reference sets"
    ):

        get_active_drg_code_set(VALID_DATE)
