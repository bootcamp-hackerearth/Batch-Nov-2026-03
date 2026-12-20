"""Clinical evidence processing and suggestion generation."""

import math
import re
import uuid
from typing import Any, Sequence

# --------------------------------------------------
# 1. Weights
# --------------------------------------------------

ASSERTION_WEIGHTS = {
    "affirmed": 1.0,
    "historical": 0.75,
    "uncertain": 0.55,
    "family_history": 0.35,
    "negated": 0.0,
}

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
# 2. Patterns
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

# Checked before negation so "could not rule out" / "not ruled out" stay uncertain
DOUBLE_NEGATIVE_UNCERTAIN_PATTERN = re.compile(
    r"\b(?:(?:can\s*not|could\s+not|unable\s+to)\s+rule\s+out|not\s+ruled\s+out)\b",
    re.IGNORECASE,
)

NEGATION_PATTERN = re.compile(
    r"\b(?:no|not|never|denies|denied|without|"
    r"negative\s+for|absence\s+of|ruled\s+out|"
    r"free\s+of|does\s+not\s+have|has\s+no|"
    r"absent|excluded)\b",
    re.IGNORECASE,
)

POST_NEGATION_PATTERN = re.compile(
    r"\b(?:ruled\s+out|excluded|absent|negative|not\s+(?:present|seen|found|confirmed))\b",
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

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_HARD_BOUNDARY = re.compile(
    r"[;\n]|\b(?:but|however|although|whereas)\b", re.IGNORECASE
)
_SUFFIX_BOUNDARY = re.compile(
    r"[;,.\n]|\b(?:but|however|although|whereas|and|or|with|without|denies|denied|no)\b",
    re.IGNORECASE,
)
_AFFIRMATION_CUE = re.compile(
    r"\b(?:has|have|had|presents?\s+with|reports?|diagnosed\s+with|positive\s+for|now\s+has)\b",
    re.IGNORECASE,
)


def _term_pattern(term: str) -> re.Pattern[str]:
    """Build a punctuation- and whitespace-tolerant regex matching rules.py."""
    tokens = _TOKEN_PATTERN.findall(term.lower())
    if tokens:
        body = r"[\s,\-/]+".join(re.escape(t) for t in tokens)
        return re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE)
    escaped = re.escape(re.sub(r"\s+", " ", term.strip())).replace(r"\ ", r"\s+")
    return re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)


# --------------------------------------------------
# 3. Section detection
# --------------------------------------------------


def detect_section(sentence: str, current_section: str = "general") -> str:
    """Identify the clinical section of a sentence."""
    for section, pattern in SECTION_PATTERNS.items():
        if re.search(pattern, sentence, re.IGNORECASE):
            return section
    return current_section


def analyze_sentences(sentences: Sequence[str]) -> dict[int, str]:
    """Identify the section for each numbered sentence.

    Explicit headers (e.g. 'Assessment:', 'PMH:') persist across later sentences;
    prose sentences starting with a keyword only apply to that single sentence.
    """
    sections = {}
    current_section = "general"

    for number, sentence in enumerate(sentences, start=1):
        matched_header = None
        for section, pattern in SECTION_PATTERNS.items():
            if re.search(pattern + r"\s*(?:[:\-]|$)", sentence, re.IGNORECASE):
                matched_header = section
                break

        if matched_header:
            current_section = matched_header
            sections[number] = current_section
        else:
            sections[number] = detect_section(sentence, current_section)

    return sections


# --------------------------------------------------
# 4. Term & assertion detection
# --------------------------------------------------


def find_matched_terms(sentence: str, terms: Sequence[str]) -> list[str]:
    """Find medical terms present in the supporting sentence."""
    matched_terms = []
    for term in terms:
        if (
            isinstance(term, str)
            and term.strip()
            and _term_pattern(term).search(sentence)
        ):
            matched_terms.append(term)
    return matched_terms


def _narrow_prefix(raw_prefix: str) -> str:
    """Keep only the active clause before the term while preserving negated lists."""
    splits = list(_HARD_BOUNDARY.finditer(raw_prefix))
    prefix = raw_prefix[splits[-1].end() :] if splits else raw_prefix

    if "," not in prefix:
        return prefix

    # Walk comma parts right-to-left to the nearest governing cue
    parts = prefix.split(",")
    for i in range(len(parts) - 1, -1, -1):
        part = parts[i]
        if (
            _AFFIRMATION_CUE.search(part)
            or NEGATION_PATTERN.search(part)
            or UNCERTAIN_PATTERN.search(part)
            or HISTORICAL_PATTERN.search(part)
            or FAMILY_PATTERN.search(part)
        ):
            return ",".join(parts[i:])

    return parts[-1]


def detect_assertion(
    sentence: str,
    term: str | None = None,
    section: str = "general",
) -> str:
    """Classify a mention as affirmed, negated, uncertain, historical, or family_history."""
    matches = (
        list(_term_pattern(term).finditer(sentence))
        if isinstance(term, str) and term.strip()
        else []
    )

    if matches:
        # Use the last mention when a term appears multiple times in the sentence
        match = matches[-1]
        prefix = _narrow_prefix(sentence[: match.start()])
        suffix = sentence[match.end() :]
        end_match = _SUFFIX_BOUNDARY.search(suffix)
        if end_match:
            suffix = suffix[: end_match.start()]
    else:
        prefix = sentence
        suffix = ""

    if DOUBLE_NEGATIVE_UNCERTAIN_PATTERN.search(
        prefix
    ) or DOUBLE_NEGATIVE_UNCERTAIN_PATTERN.search(suffix):
        return "uncertain"

    if NEGATION_PATTERN.search(prefix) or POST_NEGATION_PATTERN.search(suffix):
        return "negated"

    if FAMILY_PATTERN.search(prefix):
        return "family_history"

    if UNCERTAIN_PATTERN.search(prefix):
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
# 5. Evidence strength & suggestion generation
# --------------------------------------------------


def calculate_evidence_strength(
    assertion: str,
    section: str,
    matched_terms: Sequence[str],
    total_terms: int,
) -> float:
    """Calculate evidence strength between 0 and 1."""
    assertion_weight = ASSERTION_WEIGHTS.get(assertion, 0.0)
    section_weight = SECTION_WEIGHTS.get(section, 0.85)
    term_score = min(len(matched_terms) / total_terms, 1.0) if total_terms > 0 else 0.0

    score = assertion_weight * section_weight * (0.7 + 0.3 * term_score)
    return round(max(0.0, min(score, 1.0)), 3)


class EvidenceProcessor:
    """Process evidence and generate final medical suggestions."""

    def generate_suggestions(
        self,
        candidates: list[dict[str, Any]],
        enc_id: str,
        evidence_note_id: str,
        sentences: Sequence[str] | None = None,
        include_non_billable: bool = False,
    ) -> list[dict[str, Any]]:
        """Select the best evidence and generate suggestions."""
        sections = analyze_sentences(sentences) if sentences is not None else {}
        best_candidates: dict[tuple[str, str], dict[str, Any]] = {}

        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue

            if not include_non_billable and candidate.get("billable") is False:
                continue

            code = candidate.get("code")
            code_set_id = candidate.get("code_set_id")
            system = candidate.get("system")
            evidence = candidate.get("evidence", "")
            sentence_number = candidate.get("sentence_number")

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

            section = sections.get(sentence_number, detect_section(evidence))
            terms = candidate.get("matched_terms", [])
            if not isinstance(terms, (list, tuple)):
                terms = []

            matched_terms = find_matched_terms(evidence, terms)
            assertion = detect_assertion(
                evidence,
                term=matched_terms[0] if matched_terms else None,
                section=section,
            )
            if assertion == "negated":
                continue

            evidence_score = calculate_evidence_strength(
                assertion=assertion,
                section=section,
                matched_terms=matched_terms,
                total_terms=len(terms),
            )

            rule_score = candidate.get("rule_match_score", 0.0)
            if (
                isinstance(rule_score, bool)
                or not isinstance(rule_score, (int, float))
                or not math.isfinite(rule_score)
            ):
                rule_score = 0.0
            rule_score = max(0.0, min(float(rule_score), 1.0))

            confidence = round(rule_score * evidence_score, 3)
            key = (code_set_id, code)
            score = (confidence, evidence_score, rule_score)

            if key not in best_candidates or score > best_candidates[key]["score"]:
                best_candidates[key] = {
                    "candidate": candidate,
                    "confidence": confidence,
                    "score": score,
                }

        suggestions = []
        for selected in best_candidates.values():
            candidate = selected["candidate"]
            suggestion_type = "dx" if candidate["system"] == "ICD-10-CM" else "px"

            suggestions.append(
                {
                    "sugg_id": str(uuid.uuid4()),
                    "enc_id": enc_id,
                    "code": candidate["code"],
                    "code_set_id": candidate["code_set_id"],
                    "type": suggestion_type,
                    "confidence": selected["confidence"],
                    "evidence_note_id": evidence_note_id,
                    "evidence_sentence_no": candidate["sentence_number"],
                    "evidence_text": candidate["evidence"],
                    "status": "pending",
                }
            )

        suggestions.sort(
            key=lambda item: (
                -item["confidence"],
                item["evidence_sentence_no"],
                str(item["code"]),
            )
        )
        return suggestions
