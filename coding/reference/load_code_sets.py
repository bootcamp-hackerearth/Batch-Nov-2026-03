from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional


@dataclass
class CodeSet:
    code_set_id: str
    system: str
    version: str
    effective_from: date
    effective_to: date
    _codes: dict[str, Code] = field(default_factory=dict, repr=False, compare=False)

    def is_valid_on(self, dos: date) -> bool:
        return self.effective_from <= dos and self.effective_to >= dos

    def add_code(self, code, description, billable):
        """
        Creates new code instances

        Args:
            code (str): The medical code of diagnosis
            description (str): The description of diagnosis
            billable (bool): Whether billable code or not

        Returns:
            Code: New code instance with given values
        """
        item = Code(
            code_set_id=self.code_set_id,
            system=self.system,
            version=self.version,
            effective_from=self.effective_from,
            effective_to=self.effective_from,
            code=code,
            description=description,
            billable=billable,
        )
        self._codes[code] = item
        return item

    def parse_txt(self, fpath: Path):
        """
        Parses ICD-10 order files

        Args:
            fpath (Path): Path to the ICD-10 order file to be parsed

        Returns:
            dict[str, Code]: Dictionary with medical code as key and Code object as value
        """
        created: dict[str, Code] = {}
        with open(fpath) as f:
            for line in f:
                cleaned = line.rstrip("\r\n")
                if not cleaned:
                    continue

                # Order files are formatted in such a way that each data
                # has strict character limits
                raw_code = cleaned[6:13].strip()
                bill = cleaned[14:15].strip() == "1"
                short_desc = cleaned[16:76].strip()
                long_desc = cleaned[77:].strip()
                desc = long_desc or short_desc
                self.add_code(raw_code, desc, bill)
        return self._codes

    def get_code(self, code: str) -> Optional["Code"]:
        """
        Retrives code object for the given medical code

        Args:
            code (str): The medical code to find

        Returns:
            Code: The code object corresponding to the required medical code
        """
        return self._codes.get(code.strip().replace(".", "").upper())

    def display_codes(self, limit: int = 10) -> None:
        """
        Display codes corresponding to the codeset, up to a given limit

        Args:
            limit (int): Limits the number of code instances displayed

        Returns:
            None
        """
        for item in list(self._codes.values())[:limit]:
            print(f"{item.code}\t{item.billable}\t{item.description}")


@dataclass(kw_only=True)
class Code(CodeSet):
    code: str
    description: str
    billable: bool

    def is_billable(self) -> bool:
        return self.billable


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