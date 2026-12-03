from coding.reference.load_code_sets import load_icd10, CodeSet, Code

import pytest
from datetime import date

def test_code_validity():
    """
    Tests whether only codes with effective dates covering the DOS
    is matched correctly.

    Input:
        dos: date of service
        code: code object to check whether it is valid for given dos

    Output:
        Passes if dos falls between effective dates of given code
        Fails if it does not fit passing criterea
    """
    code = Code(
        code_set_id="icd10cm_fy2026_oct",
        system='icd10cm',
        version='fy2026_oct',
        effective_from=date(2025, 10, 1),
        effective_to=date(2026, 3, 31),
        code='A2781',
        billable=True,
        description='Aseptic meningitis in leptospirosis'
    )
    dos1 = date(2026, 1, 25)
    dos2 = date(2024, 1, 25)
    assert code.is_valid_on(dos1) == True
    assert code.is_valid_on(dos2) == False
    
