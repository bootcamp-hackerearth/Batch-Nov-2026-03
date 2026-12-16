
from pathlib import Path

from main import (
    ClinicalNote,
    PatientEncounter,
    generate_encounter_suggestions,
)
from coding.reference.load_code_sets import load_icd10


def generate_suggestions_for_encounter(encounter, notes):
    """Generate suggestions using the existing CLI suggestion engine."""

    # Load the ICD-10 code sets
    project_root = Path(__file__).resolve().parents[3]
    icd10_sets = load_icd10(project_root / "data")

    # Convert database notes into the CLI note structure
    clinical_notes = [
        ClinicalNote(
            note_id=note.note_id,
            enc_id=note.enc_id,
            author_role=note.author_role,
            text=note.text,
            signed_at=(
                note.signed_at.isoformat()
                if note.signed_at
                else ""
            ),
        )
        for note in notes
    ]

    # Convert the database encounter into the CLI structure
    cli_encounter = PatientEncounter(
        enc_id=encounter.enc_id,
        patient_ref=encounter.patient_ref,
        setting=encounter.setting,
        admit_date=encounter.admit_date,
        discharge_date=encounter.discharge_date,
        dos=encounter.dos,
        payer=encounter.payer or "",
        status=encounter.status,
        notes=clinical_notes,
        initial_drg_code="",
        expected_drg_spec={},
        suggestions=[],
    )

    # Call the existing CLI suggestion engine
    return generate_encounter_suggestions(
        cli_encounter,
        icd10_sets,
    )
