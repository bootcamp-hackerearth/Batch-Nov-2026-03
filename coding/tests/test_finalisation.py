from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from coding.finalise.checks import FinalCode, FinalisationError, finalise_encounter


def _encounter(patient_type="inpatient"):
    return SimpleNamespace(
        enc_id="ENC-001",
        dos="2026-01-15",
        patient_type=patient_type,
        status="coded",
    )


def _suggestion(status="accepted"):
    return {
        "sugg_id": "S-1",
        "enc_id": "ENC-001",
        "code": "I50.23",
        "type": "ICD-10-CM",
        "status": status,
    }


def _query(status="closed"):
    return SimpleNamespace(query_id="Q-1", enc_id="ENC-001", status=status)


def test_finalise_valid_encounter():
    enc = _encounter()
    codes = [
        FinalCode("ENC-001", "I50.23", "ICD-10-CM", seq=1, poa="Y", is_principal=True),
        FinalCode("ENC-001", "J18.9", "ICD-10-CM", seq=2, poa="N", is_principal=False),
    ]
    assert (
        finalise_encounter(
            enc, [_suggestion("accepted")], [_query("closed")], codes
        ).status
        == "final"
    )


def test_t02_unresolved_query_blocks_finalisation():
    codes = [
        FinalCode("ENC-001", "I50.23", "ICD-10-CM", seq=1, poa="Y", is_principal=True)
    ]
    for bad_status in ("open", "answered", "escalated"):
        with pytest.raises(FinalisationError, match="unresolved query"):
            finalise_encounter(
                _encounter(), [_suggestion()], [_query(bad_status)], codes
            )


def test_pending_suggestion_blocks_finalisation():
    codes = [
        FinalCode("ENC-001", "I50.23", "ICD-10-CM", seq=1, poa="Y", is_principal=True)
    ]
    with pytest.raises(FinalisationError, match="pending suggestion"):
        finalise_encounter(_encounter(), [_suggestion("pending")], [], codes)


def test_queried_suggestion_blocks_finalisation():
    codes = [
        FinalCode("ENC-001", "I50.23", "ICD-10-CM", seq=1, poa="Y", is_principal=True)
    ]
    with pytest.raises(FinalisationError, match="pending suggestion"):
        finalise_encounter(_encounter(), [_suggestion("queried")], [], codes)


def test_t07_missing_poa_blocks_inpatient():
    codes = [
        FinalCode("ENC-001", "I50.23", "ICD-10-CM", seq=1, poa=None, is_principal=True)
    ]
    with pytest.raises(FinalisationError, match="POA indicator"):
        finalise_encounter(_encounter("inpatient"), [_suggestion()], [], codes)


def test_t08_duplicate_principal_diagnosis_blocked():
    codes = [
        FinalCode("ENC-001", "I50.23", "ICD-10-CM", seq=1, poa="Y", is_principal=True),
        FinalCode("ENC-001", "I10", "ICD-10-CM", seq=1, poa="Y", is_principal=True),
    ]
    with pytest.raises(FinalisationError, match="multiple principal diagnoses"):
        finalise_encounter(_encounter(), [_suggestion()], [], codes)


def test_principal_diagnosis_sequenced_first():
    codes = [
        FinalCode(
            "ENC-001", "5A1945Z", "ICD-10-PCS", seq=1, poa=None, is_principal=False
        ),
        FinalCode("ENC-001", "I50.23", "ICD-10-CM", seq=2, poa="Y", is_principal=True),
    ]
    with pytest.raises(FinalisationError, match="sequenced first at seq 1"):
        finalise_encounter(_encounter(), [_suggestion()], [], codes)


def test_outpatient_allows_missing_poa():
    enc = _encounter(patient_type="outpatient")
    codes = [
        FinalCode("ENC-001", "I50.23", "ICD-10-CM", seq=1, poa=None, is_principal=True)
    ]
    assert (
        finalise_encounter(
            enc, [_suggestion("accepted")], [_query("closed")], codes
        ).status
        == "final"
    )


def test_invalid_code_for_dos_blocks_finalisation():
    codes = [
        FinalCode("ENC-001", "I50.23", "ICD-10-CM", seq=1, poa="Y", is_principal=True)
    ]
    with pytest.raises(FinalisationError, match="not valid for date of service"):
        finalise_encounter(
            _encounter(),
            [_suggestion("accepted")],
            [_query("closed")],
            codes,
            code_validator=lambda code, dos: False,
        )
