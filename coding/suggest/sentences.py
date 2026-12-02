import re
import pysbd


segmenter = pysbd.Segmenter(
    language="en",
    clean=False
)


ABBREVIATIONS = [
    # Titles and general
    "Dr.", "Mr.", "Mrs.", "Ms.", "Prof.", "Jr.", "Sr.",
    "e.g.", "i.e.", "etc.", "vs.", "approx.", "est.",
    "No.", "Fig.", "Ref.", "Dept.", "Hosp.",

    # Clinical abbreviations
    "Pt.", "Hx.", "Dx.", "Tx.", "Rx.", "Sx.",
    "y.o.", "mo.", "neg.", "pos.", "avg.", "max.",
    "b.i.d.", "t.i.d.", "q.i.d.",
    "q.d.", "q.o.d.", "q.a.m.", "q.p.m.", "q.h.",
    "p.r.n.", "h.s.", "a.c.", "p.c.", "u.d.",
    "p.o.", "i.v.", "i.m.", "s.c.", "subq.", "s.l.", "p.r.",
    "o.d.", "o.s.", "o.u.", "a.d.", "a.s.", "a.u.",
    "temp.", "wt.", "ht.",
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

    # Protect known abbreviations
    for abbreviation in sorted(ABBREVIATIONS, key=len, reverse=True):

        pattern = re.compile(
            re.escape(abbreviation),
            re.IGNORECASE
        )

        text = pattern.sub(
            lambda match: create_placeholder(match.group()),
            text
        )

    # Protect initials before names, e.g. A.Patel or J. Smith
    def protect_initial(match):
        placeholder = create_placeholder(match.group(1) + ".")
        return placeholder + match.group(2)

    text = re.sub(
        r'\b([A-Z])\.(\s*[A-Z][a-z])',
        protect_initial,
        text
    )

    # Protect units when followed by a lowercase continuation
    def protect_unit(match):
        return create_placeholder(match.group())

    text = re.sub(
        r'\b(?:mL|mg|mcg|kg|hr|min|wk|mo)\.(?=[a-z])',
        protect_unit,
        text,
        flags=re.IGNORECASE
    )

    # Protect q.4h., q.6h., etc.
    text = re.sub(
        r'\bq\.\d+h\.',
        protect_unit,
        text,
        flags=re.IGNORECASE
    )

    return text, protected


def restore_abbreviations(text: str, protected: dict):
    """Restore original abbreviations."""

    for placeholder, original in protected.items():
        text = text.replace(placeholder, original)

    return text


def split_sentences(text: str) -> list[str]:
    """Split clinical notes into sentences."""

    if not text or not text.strip():
        return []

    text = text.strip()

    # Handle missing spaces before uppercase beginnings
    text = re.sub(
        r'(?<=[a-z])\.(?=[A-Z])',
        '. ',
        text
    )

    # Protect abbreviations and initials
    text, protected = protect_abbreviations(text)

    # Handle missing spaces before lowercase beginnings
    text = re.sub(
        r'(?<=[.!?])(?=[a-z])',
        ' ',
        text
    )

    # Segment sentences
    sentences = segmenter.segment(text)

    # Restore abbreviations
    return [
        restore_abbreviations(sentence.strip(), protected)
        for sentence in sentences
        if sentence.strip()
    ]
