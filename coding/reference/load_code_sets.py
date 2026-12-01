from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass
class CodeSet:
    code_set_id: str
    system: str
    version: str
    effective_from: date
    effective_to: date

    def is_valid_on(self, dos:date) -> bool:
        return self.effective_from <= dos and self.effective_to >= dos


@dataclass
class Code(CodeSet):
    code: str
    description: str
    billable: bool


def parse_code_set(fpath: Path, codeset: CodeSet):
    """
    Parses ICD-10 order files

    Args:
        fpath (Path): Path to the ICD-10 order file to be parsed

    Returns:
        CodeSet: A Codeset object with parsed codes added to it
    """
    with open(fpath) as f:
        for line in f:
            cleaned = line.rstrip("\r\n")
            if not cleaned:
                continue

            # Order files are formatted in such a way that each data
            # has strict character limits
            raw_code = cleaned[6:13].strip()
            billable = bool(int(cleaned[14:15].strip()))
            short_desc = cleaned[16:76].strip()
            long_desc = cleaned[77:].strip()

            description = long_desc or short_desc

            codeset.create_code(raw_code, description, billable)

    return codeset