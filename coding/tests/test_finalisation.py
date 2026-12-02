import pytest
from finalise.checks import FinalCode, FinalisationError, finalise_encounter


def test_finalise_valid_encounter():
    """TODO: Test happy path where encounter status becomes 'final'."""
    pass


def test_t02_unresolved_query_blocks_finalisation():
    """TODO: Test T-02 & R-04 (open/escalated query raises FinalisationError)."""
    pass


def test_pending_suggestion_blocks_finalisation():
    """TODO: Test R-04 (pending suggestion raises FinalisationError)."""
    pass


def test_t07_missing_poa_blocks_inpatient():
    """TODO: Test T-07 & R-06 (inpatient diagnosis without Y/N/U/W raises FinalisationError)."""
    pass


def test_t08_duplicate_principal_diagnosis_blocked():
    """TODO: Test T-08 & R-05 (two principal diagnoses raise FinalisationError)."""
    pass


def test_principal_diagnosis_sequenced_first():
    """TODO: Test R-05 (principal diagnosis not at seq=1 raises FinalisationError)."""
    pass