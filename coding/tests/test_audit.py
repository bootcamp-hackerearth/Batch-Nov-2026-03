import pytest
from datetime import date

from coding.audit.sample import (
    AuditEncounter,
    is_eligible_for_audit,
    select_audit_sample,
    filter_monthly_encounters,
    select_monthly_audit_sample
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