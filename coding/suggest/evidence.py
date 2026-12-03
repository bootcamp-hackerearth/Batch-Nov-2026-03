
"""Clinical evidence processing and suggestion generation."""

import re
import uuid
from typing import Any, Sequence


# --------------------------------------------------
# 1. Assertion types and weights
# --------------------------------------------------

ASSERTION_WEIGHTS = {
    "affirmed": 1.0,
    "historical": 0.75,
    "uncertain": 0.55,
    "family_history": 0.35,
    "negated": 0.0,
}


# --------------------------------------------------
# 2. Clinical section weights
# --------------------------------------------------

SECTION_WEIGHTS = {
    "assessment": 1.0,
    "diagnosis": 1.0,
    "procedure": 1.0,
    "chief_complaint": 0.95,
    "hpi": 0.90,
    "plan": 0.90,
    "labs": 0.85,
    "exam": 0.85,
    "pmh": 0.75,
    "ros": 0.75,
    "family_history": 0.50,
    "general": 0.85,
}


# --------------------------------------------------
# 3. Clinical section patterns
# --------------------------------------------------

SECTION_PATTERNS = {
    "assessment": r"^\s*(?:assessment|impression|a/p)\b",
    "diagnosis": r"^\s*(?:diagnosis|diagnoses|dx)\b",
    "procedure": r"^\s*(?:procedure|procedures|px)\b",
    "chief_complaint": r"^\s*(?:chief complaint|cc)\b",
    "hpi": r"^\s*(?:history of present illness|hpi)\b",
    "plan": r"^\s*plan\b",
    "labs": r"^\s*(?:labs?|laboratory|imaging|results)\b",
    "exam": r"^\s*(?:physical exam|examination|vitals)\b",
    "pmh": r"^\s*(?:past medical history|pmh|psh)\b",
    "ros": r"^\s*(?:review of systems|ros)\b",
    "family_history": r"^\s*(?:family history|fhx|fh)\b",
}


# --------------------------------------------------
# 4. Assertion patterns
# --------------------------------------------------

NEGATION_PATTERN = re.compile(
    r"\b(?:no|not|never|denies|denied|without|"
    r"negative\s+for|absence\s+of|ruled\s+out|"
    r"free\s+of|does\s+not\s+have|has\s+no|"
    r"absent|excluded)\b",
    re.IGNORECASE,
)

UNCERTAIN_PATTERN = re.compile(
    r"\b(?:possible|possibly|probable|probably|"
    r"suspected|suspect|likely|may\s+have|"
    r"could\s+be|might\s+be|rule\s+out|r/o|"
    r"cannot\s+rule\s+out|questionable|consider)\b",
    re.IGNORECASE,
)

HISTORICAL_PATTERN = re.compile(
    r"\b(?:history\s+of|hx\s+of|past\s+medical\s+history|"
    r"previous|previously|prior|former|resolved|"
    r"remote|status\s+post|s/p)\b",
    re.IGNORECASE,
)

FAMILY_PATTERN = re.compile(
    r"\b(?:family\s+history|fhx|mother\s+had|"
    r"father\s+had|parent\s+had|runs\s+in\s+the\s+family)\b",
    re.IGNORECASE,
)


# --------------------------------------------------
# 5. Section detection
# --------------------------------------------------

def detect_section(
    sentence: str,
    current_section: str = "general"
) -> str:
    """Identify the clinical section of a sentence."""

    for section, pattern in SECTION_PATTERNS.items():
        if re.search(pattern, sentence, re.IGNORECASE):
            return section

    return current_section


def analyze_sentences(
    sentences: Sequence[str]
) -> dict[int, str]:
    """Identify the section for each numbered sentence."""

    sections = {}
    current_section = "general"

    for number, sentence in enumerate(sentences, start=1):
        current_section = detect_section(
            sentence,
            current_section
        )

        sections[number] = current_section

    return sections


# --------------------------------------------------
# 6. Find matched medical terms
# --------------------------------------------------

def find_matched_terms(
    sentence: str,
    terms: Sequence[str]
) -> list[str]:
    """Find medical terms present in the supporting sentence."""

    matched_terms = []

    for term in terms:
        if not isinstance(term, str) or not term.strip():
            continue

        pattern = re.compile(
            r"(?<!\w)" +
            re.escape(term.strip()).replace(r"\ ", r"\s+") +
            r"(?!\w)",
            re.IGNORECASE
        )

        if pattern.search(sentence):
            matched_terms.append(term)

    return matched_terms


# --------------------------------------------------
# 7. Assertion detection
# --------------------------------------------------

def detect_assertion(
    sentence: str,
    term: str | None = None,
    section: str = "general"
) -> str:
    """Identify whether a medical condition is affirmed,
    negated, uncertain, historical or related to family history.
    """

    # Find the position of the medical term
    match = None

    if term:
        pattern = re.compile(
            r"(?<!\w)" +
            re.escape(term.strip()).replace(r"\ ", r"\s+") +
            r"(?!\w)",
            re.IGNORECASE
        )

        match = pattern.search(sentence)

    if match:
        # Only consider the clause containing the medical term.
        prefix = sentence[:match.start()]
        suffix = sentence[match.end():]

        # Ignore earlier clauses separated by contrast words.
        boundary = list(
            re.finditer(
                r"[;,\n]|\b(?:but|however|although|whereas)\b",
                prefix,
                re.IGNORECASE
            )
        )

        if boundary:
            prefix = prefix[boundary[-1].end():]

    else:
        prefix = sentence
        suffix = ""

    if NEGATION_PATTERN.search(prefix) or NEGATION_PATTERN.search(suffix):
        return "negated"

    if FAMILY_PATTERN.search(prefix):
        return "family_history"

    if UNCERTAIN_PATTERN.search(prefix) or UNCERTAIN_PATTERN.search(suffix):
        return "uncertain"

    if HISTORICAL_PATTERN.search(prefix):
        return "historical"

    if sentence.rstrip().endswith("?"):
        return "uncertain"

    if section == "family_history":
        return "family_history"

    if section == "pmh":
        return "historical"

    return "affirmed"


# --------------------------------------------------
# 8. Calculate evidence strength
# --------------------------------------------------

def calculate_evidence_strength(
    assertion: str,
    section: str,
    matched_terms: Sequence[str],
    total_terms: int
) -> float:
    """Calculate evidence strength between 0 and 1."""

    assertion_weight = ASSERTION_WEIGHTS.get(assertion, 0.0)
    section_weight = SECTION_WEIGHTS.get(section, 0.85)

    if total_terms > 0:
        term_score = len(matched_terms) / total_terms
    else:
        term_score = 0.0

    score = (
        assertion_weight
        * section_weight
        * (0.7 + 0.3 * term_score)
    )

    return round(max(0.0, min(score, 1.0)), 3)


# --------------------------------------------------
# 9. Evidence processor
# --------------------------------------------------

class EvidenceProcessor:
    """Process evidence and generate final medical suggestions."""

    def generate_suggestions(
        self,
        candidates: list[dict[str, Any]],
        enc_id: str,
        evidence_note_id: str,
        sentences: Sequence[str] | None = None
    ) -> list[dict[str, Any]]:
        """Select the best evidence and generate suggestions."""

        sections = {}

        if sentences is not None:
            sections = analyze_sentences(sentences)

        best_candidates = {}

        for candidate in candidates:

            code = candidate.get("code")
            code_set_id = candidate.get("code_set_id")
            system = candidate.get("system")
            evidence = candidate.get("evidence", "")
            sentence_number = candidate.get("sentence_number")

            # Validate required candidate information
            if not code or not code_set_id:
                continue

            if system not in ("ICD-10-CM", "ICD-10-PCS"):
                continue

            if not isinstance(evidence, str) or not evidence.strip():
                continue

            if (
                not isinstance(sentence_number, int)
                or isinstance(sentence_number, bool)
                or sentence_number < 1
            ):
                continue

            # Get clinical section
            section = sections.get(
                sentence_number,
                detect_section(evidence)
            )

            terms = candidate.get("matched_terms", [])

            if not isinstance(terms, (list, tuple)):
                terms = []

            # Find supporting medical terms
            matched_terms = find_matched_terms(
                evidence,
                terms
            )

            # Detect assertion
            assertion = detect_assertion(
                evidence,
                term=matched_terms[0] if matched_terms else None,
                section=section
            )

            # Do not generate suggestions from negated evidence
            if assertion == "negated":
                continue

            # Calculate evidence strength
            evidence_score = calculate_evidence_strength(
                assertion=assertion,
                section=section,
                matched_terms=matched_terms,
                total_terms=len(terms)
            )

            # Retrieve classifier score
            rule_score = candidate.get("rule_match_score", 0.0)

            if not isinstance(rule_score, (int, float)):
                rule_score = 0.0

            rule_score = max(0.0, min(float(rule_score), 1.0))

            # Select the strongest evidence for each code
            key = (code_set_id, code)

            score = (evidence_score, rule_score)

            if (
                key not in best_candidates
                or score > best_candidates[key]["score"]
            ):
                best_candidates[key] = {
                    "candidate": candidate,
                    "assertion": assertion,
                    "evidence_score": evidence_score,
                    "rule_score": rule_score,
                    "score": score,
                }

        # Create final suggestion records
        suggestions = []

        for selected in best_candidates.values():

            candidate = selected["candidate"]

            if candidate["system"] == "ICD-10-CM":
                suggestion_type = "dx"
            else:
                suggestion_type = "px"

            confidence = (
                selected["rule_score"]
                * selected["evidence_score"]
            )

            suggestions.append({
                "sugg_id": str(uuid.uuid4()),
                "enc_id": enc_id,
                "code": candidate["code"],
                "code_set_id": candidate["code_set_id"],
                "type": suggestion_type,
                "confidence": round(confidence, 3),
                "evidence_note_id": evidence_note_id,
                "evidence_sentence_no": candidate["sentence_number"],
                "evidence_text": candidate["evidence"],
                "status": "pending",
            })

        return suggestions