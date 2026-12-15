import pytest

from coding.suggest.sentences import (
    split_sentences,
    protect_abbreviations,
    restore_abbreviations
)


def test_empty_text():
    assert split_sentences("") == []


def test_whitespace_text():
    assert split_sentences("   ") == []


def test_single_sentence():
    result = split_sentences("Patient has diabetes.")
    assert result == ["Patient has diabetes."]


def test_multiple_sentences():
    result = split_sentences(
        "Patient has diabetes. Patient reports fever. No cough."
    )
    assert result == [
        "Patient has diabetes.",
        "Patient reports fever.",
        "No cough."
    ]


def test_missing_space_after_period_uppercase():
    result = split_sentences(
        "Patient has diabetes.Denies chest pain."
    )
    assert result == [
        "Patient has diabetes.",
        "Denies chest pain."
    ]


def test_missing_space_after_period_lowercase():
    result = split_sentences(
        "Patient reported sharp pain.she took ibuprofen."
    )
    assert result == [
        "Patient reported sharp pain.",
        "she took ibuprofen."
    ]


def test_doctor_abbreviation():
    result = split_sentences(
        "Dr. Smith examined the patient. Patient is stable."
    )
    assert result == [
        "Dr. Smith examined the patient.",
        "Patient is stable."
    ]


def test_multiple_abbreviations():
    result = split_sentences(
        "Pt. has a Hx. of diabetes. Rx. was prescribed."
    )
    assert result == [
        "Pt. has a Hx. of diabetes.",
        "Rx. was prescribed."
    ]


def test_initials_before_names():
    result = split_sentences(
        "A. Patel examined the patient. J. Smith reviewed the report."
    )
    assert result == [
        "A. Patel examined the patient.",
        "J. Smith reviewed the report."
    ]


def test_clinical_dosage_abbreviations():
    result = split_sentences(
        "Patient takes medication p.o. daily. Follow-up is required."
    )
    assert result == [
        "Patient takes medication p.o. daily.",
        "Follow-up is required."
    ]




def test_extra_spaces():
    result = split_sentences(
        "Patient has fever.    Patient reports pain."
    )
    assert result == [
        "Patient has fever.",
        "Patient reports pain."
    ]


def test_protect_and_restore_abbreviations():
    original = "Dr. Smith examined the Pt."

    protected_text, protected = protect_abbreviations(original)
    restored_text = restore_abbreviations(protected_text, protected)

    assert restored_text == original


def test_text_with_newlines():
    result = split_sentences(
        "Patient has fever.\nPatient reports headache."
    )
    assert result == [
        "Patient has fever.",
        "Patient reports headache."
    ]