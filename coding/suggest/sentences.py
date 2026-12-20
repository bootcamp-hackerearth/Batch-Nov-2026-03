import re

try:
    import pysbd  # type: ignore[import-untyped]

    segmenter = pysbd.Segmenter(language="en", clean=False)
except ImportError:  #  when pysbd is not installed
    pysbd = None

    class _FallbackSegmenter:
        """Regex sentence segmenter used when pysbd is unavailable."""

        _SPLIT_PATTERN = re.compile(r"(?<=[.!?])\s+")

        def segment(self, text: str) -> list[str]:
            if not text or not text.strip():
                return []
            return [part for part in self._SPLIT_PATTERN.split(text) if part]

    segmenter = _FallbackSegmenter()


# Abbreviations that precede a capitalized word within the same sentence
TITLE_ABBREVIATIONS = {
    "dr.",
    "mr.",
    "mrs.",
    "ms.",
    "prof.",
    "jr.",
    "sr.",
    "no.",
    "fig.",
    "ref.",
    "dept.",
    "hosp.",
    "pt.",
    "hx.",
    "dx.",
    "tx.",
    "rx.",
    "sx.",
}

ABBREVIATIONS = [
    # Titles and general
    "Dr.",
    "Mr.",
    "Mrs.",
    "Ms.",
    "Prof.",
    "Jr.",
    "Sr.",
    "e.g.",
    "i.e.",
    "etc.",
    "vs.",
    "approx.",
    "est.",
    "No.",
    "Fig.",
    "Ref.",
    "Dept.",
    "Hosp.",
    # Clinical abbreviations
    "Pt.",
    "Hx.",
    "Dx.",
    "Tx.",
    "Rx.",
    "Sx.",
    "y.o.",
    "mo.",
    "neg.",
    "pos.",
    "avg.",
    "max.",
    "b.i.d.",
    "t.i.d.",
    "q.i.d.",
    "q.d.",
    "q.o.d.",
    "q.a.m.",
    "q.p.m.",
    "q.h.",
    "p.r.n.",
    "h.s.",
    "a.c.",
    "p.c.",
    "u.d.",
    "p.o.",
    "i.v.",
    "i.m.",
    "s.c.",
    "subq.",
    "s.l.",
    "p.r.",
    "o.d.",
    "o.s.",
    "o.u.",
    "a.d.",
    "a.s.",
    "a.u.",
    "temp.",
    "wt.",
    "ht.",
]


def protect_abbreviations(text: str):
    """Temporarily replace abbreviations with unique placeholders."""

    protected = {}
    index = 0

    def create_placeholder(original: str):
        nonlocal index

        while True:
            placeholder = f"ZXQPLACEHOLDER{index}XZ"
            index += 1

            if placeholder not in text:
                protected[placeholder] = original
                return placeholder

    # Protect known abbreviations with a leading word boundary so suffixes of
    # ordinary words (e.g. "chest.", "symptoms.", "right.") are not matched.
    for abbreviation in sorted(ABBREVIATIONS, key=len, reverse=True):
        is_title = abbreviation.lower() in TITLE_ABBREVIATIONS
        pattern = re.compile(r"(?<!\w)" + re.escape(abbreviation), re.IGNORECASE)

        def replace_abbr(match, _is_title=is_title):
            matched_text = match.group()
            after = text[match.end() :]

            # If a non-title abbreviation is immediately followed by a new
            # capitalized sentence, keep the final period exposed so the
            # segmenter can split while still protecting any internal dots.
            if not _is_title and re.match(r"\s+[A-Z][a-z]", after):
                stem = matched_text[:-1]
                if "." in stem:
                    return create_placeholder(stem) + "."
                return matched_text

            return create_placeholder(matched_text)

        text = pattern.sub(replace_abbr, text)

    # Protect initials before names, e.g. A.Patel or J. Smith
    def protect_initial(match):
        placeholder = create_placeholder(match.group(1) + ".")
        return placeholder + match.group(2)

    text = re.sub(r"\b([A-Z])\.(\s*[A-Z][a-z])", protect_initial, text)

    # Protect units when followed by a lowercase continuation (with or without space)
    def protect_unit(match):
        return create_placeholder(match.group())

    text = re.sub(
        r"\b(?:mL|mg|mcg|kg|hr|min|wk)\.(?=\s*[a-z])",
        protect_unit,
        text,
        flags=re.IGNORECASE,
    )

    # Protect q.4h., q.6h., etc.
    text = re.sub(r"\bq\.\d+h\.", protect_unit, text, flags=re.IGNORECASE)

    return text, protected


def restore_abbreviations(text: str, protected: dict):
    """Restore original abbreviations."""

    for placeholder, original in protected.items():
        text = text.replace(placeholder, original)

    return text


def _split_line(line: str) -> list[str]:
    """Segment a single non-empty line into sentences."""

    # Protect abbreviations and initials before normalizing missing spaces
    text, protected = protect_abbreviations(line)

    # Handle missing spaces before uppercase beginnings
    text = re.sub(r"(?<=[a-z])\.(?=[A-Z])", ". ", text)

    # Handle missing spaces before lowercase beginnings
    text = re.sub(r"(?<=[.!?])(?=[a-z])", " ", text)

    # Segment sentences
    sentences = segmenter.segment(text)

    # Restore abbreviations
    return [
        restore_abbreviations(sentence.strip(), protected)
        for sentence in sentences
        if sentence.strip()
    ]


def split_sentences(text: str) -> list[str]:
    """Split clinical notes into sentences."""

    if not isinstance(text, str) or not text.strip():
        return []

    result: list[str] = []
    for raw_line in re.split(r"\r?\n+", text.strip()):
        line = raw_line.strip()
        if not line:
            continue
        result.extend(_split_line(line))

    return result
