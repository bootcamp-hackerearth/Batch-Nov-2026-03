from datetime import date
from pathlib import Path
import sys
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CODING_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"

if str(CODING_DIR) not in sys.path:
    sys.path.insert(0, str(CODING_DIR))

from coding.reference.load_code_sets import load_icd10
from coding.suggest.classifier import CodeSuggestionClassifier
from coding.suggest.evidence import EvidenceProcessor
from coding.suggest.rules import generate_rule_candidates
from coding.suggest.sentences import split_sentences


@pytest.fixture(scope="module")
def code_sets():
    """Load ICD-10 code sets from data/ using reference/load_code_sets.py."""
    loaded = load_icd10(DATA_DIR)
    assert loaded, f"No code sets loaded from {DATA_DIR}"
    return loaded


def test_t03_evidence_present_pneumonia_suggestion(code_sets):
    """T-03 (Evidence Present): Verify pneumonia note produces dx suggestion with valid evidence."""
    enc_id = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
    note_id = "f1e2d3c4-b5a6-4d7e-8f9a-0b1c2d3e4f5a"
    dos = date(2026, 1, 15)

    clinical_note = (
        "HPI: Pt. presented to Dr. A. Patel with cough and shortness of breath. "
        "Assessment: Community-acquired pneumonia confirmed on chest imaging. "
        "PMH: Hx. of essential hypertension."
    )

    # 1. sentences.py - split clinical note into sentences
    sentences = split_sentences(clinical_note)
    assert len(sentences) == 3

    # 2. rules.py - match ICD-10-CM and ICD-10-PCS candidates from the loaded code sets
    rule_candidates = generate_rule_candidates(
        sentences=sentences,
        code_sets=code_sets,
        dos=dos,
    )
    assert len(rule_candidates) > 0

    # 3. classifier.py - score candidates
    classifier = CodeSuggestionClassifier()
    scored_candidates = classifier.score_candidates(rule_candidates)
    assert len(scored_candidates) == len(rule_candidates)

    # 4. evidence.py - select supporting evidence and build final suggestions
    processor = EvidenceProcessor()
    suggestions = processor.generate_suggestions(
        candidates=scored_candidates,
        enc_id=enc_id,
        evidence_note_id=note_id,
        sentences=sentences,
    )

    pneumonia_suggestions = []
    for sugg in suggestions:
        if sugg["type"] != "dx":
            continue
        cs = code_sets.get(sugg["code_set_id"])
        code_obj = cs.get_code(sugg["code"]) if cs is not None else None
        if code_obj is not None and "pneumonia" in code_obj.description.lower():
            pneumonia_suggestions.append(sugg)

    assert len(pneumonia_suggestions) >= 1
    assert any(s["code"] == "J189" for s in pneumonia_suggestions)

    for suggestion in pneumonia_suggestions:
        sentence_no = suggestion["evidence_sentence_no"]
        evidence_text = suggestion["evidence_text"]

        assert suggestion["enc_id"] == enc_id
        assert suggestion["evidence_note_id"] == note_id
        assert suggestion["type"] == "dx"
        assert suggestion["confidence"] > 0
        assert suggestion["status"] == "pending"

        assert isinstance(sentence_no, int)
        assert 1 <= sentence_no <= len(sentences)
        assert sentence_no == 2

        assert isinstance(evidence_text, str)
        assert evidence_text.strip() != ""
        assert evidence_text == sentences[sentence_no - 1]
        assert "pneumonia" in evidence_text.lower()
