import pytest
from datetime import date

from coding.audit.sample import (
    AuditEncounter,
    is_eligible_for_audit,
    select_audit_sample,
    filter_monthly_encounters,
    select_monthly_audit_sample,
    create_audit_encounter,
    validate_drg_weight
)


def test_increased_drg_weight():
    assert is_eligible_for_audit(1.2, 2.0) is True


def test_equal_drg_weight():
    assert is_eligible_for_audit(1.5, 1.5) is False


def test_decreased_drg_weight():
    assert is_eligible_for_audit(2.0, 1.2) is False


def test_t06_audit_sample():
    encounters = [
        AuditEncounter(f"ENC{i:03d}", 1.2, 2.0)
        for i in range(1, 101)
    ]

    selected = select_audit_sample(encounters)

    assert len(selected) == 10
    assert len(set(selected)) == 10
    assert all(
        enc_id in {e.enc_id for e in encounters}
        for enc_id in selected
    )
def test_mixed_encounters():
    encounters = [
        AuditEncounter(f"ENC{i:03d}", 1.2, 2.0)
        for i in range(1, 101)
    ] + [
        AuditEncounter(f"ENC{i:03d}", 2.0, 1.2)
        for i in range(101, 201)
    ]

    selected = select_audit_sample(encounters)

    assert len(selected) == 10
    assert all(
        int(enc_id[3:]) <= 100
        for enc_id in selected
    )


def test_empty_encounters():
    assert select_audit_sample([]) == []


def test_no_eligible_encounters():
    encounters = [
        AuditEncounter("ENC001", 2.0, 1.2),
        AuditEncounter("ENC002", 1.5, 1.5)
    ]

    assert select_audit_sample(encounters) == []


def test_random_seed():
    encounters = [
        AuditEncounter(f"ENC{i:03d}", 1.2, 2.0)
        for i in range(1, 101)
    ]

    first = select_audit_sample(encounters, seed=42)
    second = select_audit_sample(encounters, seed=42)

    assert first == second

def test_monthly_filtering():
    encounters = [
        AuditEncounter("ENC001", 1.2, 2.0, date(2026, 11, 25)),
        AuditEncounter("ENC002", 1.2, 2.0, date(2026, 12, 1)),
        AuditEncounter("ENC003", 1.2, 2.0, date(2026, 12, 2)),
        AuditEncounter("ENC004", 1.2, 2.0, date(2025, 12, 5))
    ]

    result = filter_monthly_encounters(encounters, 2026, 12)

    assert [e.enc_id for e in result] == ["ENC002", "ENC003"]


def test_monthly_audit_sample():
    encounters = [
        AuditEncounter(f"ENC{i:03d}", 1.2, 2.0, date(2026, 12, 1))
        for i in range(1, 101)
    ] + [
        AuditEncounter(f"ENC{i:03d}", 2.0, 1.2, date(2026, 12, 1))
        for i in range(101, 201)
    ] + [
        AuditEncounter(f"ENC{i:03d}", 1.2, 2.0, date(2026, 11, 1))
        for i in range(201, 301)
    ]

    selected = select_monthly_audit_sample(encounters, 2026, 12)

    assert len(selected) == 10
    assert len(set(selected)) == 10
    assert all(
        enc_id in {f"ENC{i:03d}" for i in range(1, 101)}
        for enc_id in selected
    )
def test_invalid_sample_percentage():
    with pytest.raises(ValueError):
        select_audit_sample([], sample_pct=150)


def test_negative_initial_weight():
    with pytest.raises(ValueError):
        AuditEncounter("ENC001", -1.2, 2.0)


def test_negative_final_weight():
    with pytest.raises(ValueError):
        AuditEncounter("ENC001", 1.2, -2.0)


def test_invalid_month():
    with pytest.raises(ValueError):
        filter_monthly_encounters([], 2026, 13)


def test_missing_finalisation_date():
    encounters = [
        AuditEncounter("ENC001", 1.2, 2.0)
    ]

    with pytest.raises(ValueError):
        filter_monthly_encounters(encounters, 2026, 12)
def test_create_audit_encounter():
    def mock_weight_lookup(drg_code, discharge_date):
        weights = {
            "195": 1.2,
            "193": 2.0
        }
        return weights[drg_code]

    result = create_audit_encounter(
        enc_id="ENC001",
        initial_drg_code="195",
        final_drg_code="193",
        discharge_date=date(2026, 12, 1),
        finalised_date=date(2026, 12, 2),
        weight_lookup=mock_weight_lookup
    )

    assert result.enc_id == "ENC001"
    assert result.initial_weight == 1.2
    assert result.final_weight == 2.0
    assert result.finalised_date == date(2026, 12, 2)

    assert is_eligible_for_audit(
        result.initial_weight,
        result.final_weight
    ) is True


def test_audit_weight_lookup_discharge_date():
    lookup_dates = []

    def mock_weight_lookup(drg_code, discharge_date):
        lookup_dates.append(discharge_date)
        return 1.5

    create_audit_encounter(
        enc_id="ENC002",
        initial_drg_code="195",
        final_drg_code="193",
        discharge_date=date(2026, 9, 30),
        finalised_date=date(2026, 10, 1),
        weight_lookup=mock_weight_lookup
    )

    assert lookup_dates == [
        date(2026, 9, 30),
        date(2026, 9, 30)
    ]

def test_valid_drg_weight():
    assert validate_drg_weight(1.5) is None


@pytest.mark.parametrize("weight", [
    None,
    -1.0,
    float("inf"),
    float("nan"),
    "invalid",
    True
])
def test_invalid_drg_weight(weight):
    with pytest.raises(ValueError):
        validate_drg_weight(weight)


def test_missing_reference_weight():
    with pytest.raises(
        ValueError,
        match="DRG reference weight is missing"
    ):
        create_audit_encounter(
            enc_id="ENC001",
            initial_drg_code="195",
            final_drg_code="193",
            discharge_date=date(2026, 12, 1),
            finalised_date=date(2026, 12, 2),
            weight_lookup=lambda code, dos: None
        )
from datetime import date
from coding.grouping.drg import create_drg_result
from coding.audit.sample import create_audit_from_drg_result


@pytest.mark.parametrize(
    "initial_weight, final_weight, expected",
    [
        (1.2, 1.8, True),
        (1.8, 1.2, False),
        (1.5, 1.5, False),
    ],
)
def test_audit_from_drg_result(
    initial_weight, final_weight, expected
):
    result = create_drg_result(
        "ENC001", "322", "FY2025-APR"
    )

    weights = {
        "399": initial_weight,
        "322": final_weight
    }

    audit = create_audit_from_drg_result(
        "399",
        result,
        date(2025, 5, 15),
        date(2025, 5, 16),
        lambda code, dos: weights.get(code)
    )

    assert audit.enc_id == "ENC001"
    assert audit.initial_weight == initial_weight
    assert audit.final_weight == final_weight
    assert is_eligible_for_audit(
        audit.initial_weight,
        audit.final_weight
    ) == expected

    
def test_reference_drg_weight_lookup():
    from datetime import date
    from coding.reference.drg_loader import load_drg
    from coding.audit.sample import build_drg_weight_lookup

    lookup = build_drg_weight_lookup(load_drg())

    assert lookup("399", date(2025, 5, 15)) == 1.1238
    assert lookup("322", date(2025, 5, 15)) == 1.8092


@pytest.mark.parametrize(
    "day, expected_322, expected_399, expected_470",
    [
        (date(2025, 3, 31), None, None, None),
        (date(2025, 4, 1), 1.8092, 1.1238, 1.8855),
        (date(2025, 9, 30), 1.8092, 1.1238, 1.8855),
        (date(2025, 10, 1), 1.7630, 1.1447, 1.9289),
        (date(2026, 3, 31), 1.7630, 1.1447, 1.9289),
        (date(2026, 4, 1), None, None, None),
    ],
)
def test_table5_weight_boundaries(day, expected_322, expected_399, expected_470):
    from coding.audit.sample import build_drg_weight_lookup
    from coding.reference.drg_loader import load_drg

    sets = load_drg(periods={"fy2025_apr", "fy2026_oct"})
    lookup = build_drg_weight_lookup(sets)
    assert lookup("322", day) == expected_322
    assert lookup("399", day) == expected_399
    assert lookup("470", day) == expected_470


def test_reference_drg_weight_lookup_missing_release():
    from datetime import date
    from coding.reference.drg_loader import load_drg
    from coding.audit.sample import build_drg_weight_lookup

    # Deliberately omit FY2026 to verify there is no fallback to FY2025.
    lookup = build_drg_weight_lookup(load_drg(periods={"fy2025_apr"}))
    assert lookup("322", date(2025, 9, 30)) == 1.8092
    assert lookup("322", date(2025, 10, 15)) is None


def test_reference_drg_weight_lookup_invalid_code():
    from datetime import date
    from coding.reference.drg_loader import load_drg
    from coding.audit.sample import build_drg_weight_lookup

    lookup = build_drg_weight_lookup(load_drg())

    assert lookup("INVALID", date(2025, 5, 15)) is None


@pytest.mark.parametrize(
    "initial_drg, diagnosis, procedure, final_drg, expected",
    [
        ("399", "I2102", "027034Z", "322", True),
        ("322", "I2102", "027034Z", "322", False),
        ("322", "K3530", "0DTJ4ZZ", "399", False),
    ],
)
def test_group_and_check_audit(
    initial_drg, diagnosis, procedure, final_drg, expected
):
    from types import SimpleNamespace
    from coding.audit.sample import (
        group_and_check_audit,
        build_drg_weight_lookup
    )
    from coding.reference.drg_loader import load_drg

    codes = [
        SimpleNamespace(
            encounter_id="ENC001",
            code=diagnosis,
            code_type="ICD-10-CM",
            seq=1
        ),
        SimpleNamespace(
            encounter_id="ENC001",
            code=procedure,
            code_type="ICD-10-PCS",
            seq=2
        )
    ]

    result = group_and_check_audit(
        enc_id="ENC001",
        status="final",
        patient_type="inpatient",
        discharge_date=date(2025, 5, 15),
        finalised_date=date(2025, 5, 16),
        final_codes=codes,
        initial_drg_code=initial_drg,
        weight_lookup=build_drg_weight_lookup(load_drg())
    )

    weights = {
        "399": 1.1238,
        "322": 1.8092
    }

    assert result["enc_id"] == "ENC001"
    assert result["initial_drg_code"] == initial_drg
    assert result["final_drg_code"] == final_drg
    assert result["drg_version"] == "FY2025-APR"
    assert result["initial_weight"] == weights[initial_drg]
    assert result["final_weight"] == weights[final_drg]
    assert result["finalised_date"] == "2025-05-16"
    assert result["eligible_for_audit"] is expected