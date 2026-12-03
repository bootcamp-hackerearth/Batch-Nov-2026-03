"""Rule-based clinical phrase matching for ICD code candidates."""

from datetime import date
import re
from typing import Any


_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_PAREN_PATTERN = re.compile(r"\s*\([^)]*\)")
_TRAILING_UNSPECIFIED_PATTERN = re.compile(
    r",\s*(?:unspecified(?:\s+organism|\s+site|\s+type)?|nos|nec|not\s+elsewhere\s+classified)\s*$",
    re.IGNORECASE,
)


def normalize_text(text: str) -> str:
    """Lowercase text and collapse whitespace."""
    return re.sub(r"\s+", " ", text.lower()).strip()


def _get_field(obj: Any, name: str, default: Any = None) -> Any:
    """Read a field from either a dict or an object."""
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def prepare_match_pattern(term: str) -> re.Pattern[str]:
    """Create a whole-word/phrase regex pattern for a medical term."""
    escaped = re.escape(normalize_text(term)).replace(r"\ ", r"\s+")
    return re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)


def find_matching_terms(sentence: str, terms: list[str]) -> list[str]:
    """Find which candidate terms appear in a sentence."""
    normalized_sentence = normalize_text(sentence)
    sentence_tokens = set(_TOKEN_PATTERN.findall(normalized_sentence))
    matched_terms: list[str] = []

    for term in terms:
        if not term or not term.strip():
            continue

        term_tokens = set(_TOKEN_PATTERN.findall(term.lower()))
        if term_tokens and not term_tokens.issubset(sentence_tokens):
            continue

        if prepare_match_pattern(term).search(normalized_sentence):
            matched_terms.append(term)

    return list(dict.fromkeys(matched_terms))


def get_record_terms(code_obj: Any) -> list[str]:
    """Extract searchable terms and simplified phrasing from a Code object or dict."""
    terms: list[str] = []
    description = _get_field(code_obj, "description", "")

    if isinstance(description, str) and description.strip():
        desc = description.strip()
        terms.append(desc)

        no_parens = re.sub(r"\s+", " ", _PAREN_PATTERN.sub("", desc)).strip(" ,")
        if len(no_parens) >= 4:
            terms.append(no_parens)

        for variant in (desc, no_parens):
            short = _TRAILING_UNSPECIFIED_PATTERN.sub("", variant).strip(" ,")
            if len(short) >= 4 and _TOKEN_PATTERN.search(short):
                terms.append(short)

    return list(dict.fromkeys(terms))


def _get_codes(code_set: Any) -> list[Any]:
    """Return the list of Code entries from a CodeSet object or dict."""
    if isinstance(code_set, dict):
        codes = code_set.get("codes", code_set)
        return list(codes.values()) if isinstance(codes, dict) else list(codes)

    codes = getattr(code_set, "codes", None) or getattr(code_set, "_codes", {})
    if callable(codes):
        codes = codes()
    return list(codes.values()) if isinstance(codes, dict) else list(codes)


def match_sentence(
    sentence: str,
    sentence_number: int,
    code_set: Any,
    include_non_billable: bool = True,
) -> list[dict[str, Any]]:
    """Match sentence against codes in a CodeSet."""
    if not sentence or not sentence.strip():
        return []

    cs_id = _get_field(code_set, "code_set_id")
    cs_system = _get_field(code_set, "system") or _get_field(code_set, "code_set")
    cs_version = _get_field(code_set, "version")
    candidates: list[dict[str, Any]] = []

    for code_obj in _get_codes(code_set):
        billable = bool(_get_field(code_obj, "billable", True))
        if not include_non_billable and not billable:
            continue

        matched_terms = find_matching_terms(sentence, get_record_terms(code_obj))
        if matched_terms:
            candidates.append({
                "code": _get_field(code_obj, "code"),
                "description": _get_field(code_obj, "description"),
                "code_set_id": _get_field(code_obj, "code_set_id") or cs_id,
                "system": _get_field(code_obj, "system") or cs_system,
                "version": _get_field(code_obj, "version") or cs_version,
                "billable": billable,
                "sentence_number": sentence_number,
                "evidence": sentence,
                "matched_terms": matched_terms,
                "rule_match": True,
            })

    return candidates


def generate_rule_candidates(
    sentences: list[str],
    code_sets: dict[str, Any] | list[Any],
    dos: date,
    system: str | None = None,
    include_non_billable: bool = True,
) -> list[dict[str, Any]]:
    """Generate candidate codes for sentences across active CodeSets."""
    if not sentences or not code_sets:
        return []

    sets = code_sets.values() if isinstance(code_sets, dict) else code_sets
    all_candidates: list[dict[str, Any]] = []

    for code_set in sets:
        cs_system = _get_field(code_set, "system") or _get_field(code_set, "code_set")
        if system is not None and cs_system != system:
            continue

        if not code_set.is_valid_on(dos):
            continue

        for number, sentence in enumerate(sentences, start=1):
            all_candidates.extend(
                match_sentence(
                    sentence=sentence,
                    sentence_number=number,
                    code_set=code_set,
                    include_non_billable=include_non_billable,
                )
            )

    return all_candidates
