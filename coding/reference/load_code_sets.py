from __future__ import annotations
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

DIR_PATTERN = re.compile(r"^fy(20\d{2})_(apr|oct)$")

__all__ = [
    "Code",
    "CodeSet",
    "InvalidCodeDateError",
    "load_icd10",
]


class InvalidCodeDateError(ValueError):
    def __init__(
        self,
        code: str,
        dos: date,
        effective_from: date,
        effective_to: date,
    ) -> None:
        self.code = code
        self.dos = dos
        self.effective_from = effective_from
        self.effective_to = effective_to
        super().__init__(
            f"Code '{code}' invalid on DOS {dos.isoformat()} "
            f"(effective {effective_from.isoformat()}..{effective_to.isoformat()})"
        )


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

    def validate_on(self, dos: date):
        if not self.is_valid_on(dos):
            raise InvalidCodeDateError(
                self.code_set_id, dos, self.effective_from, self.effective_to
            )

    def get_related_codes(self, code: str) -> list["Code"]:
        target = code.strip().replace(".", "").upper()
        if len(target) < 3 or target not in self._codes:
            return []

        prefix = target[:3]
        return [
            item
            for candidate_code, item in self._codes.items()
            if candidate_code != target and candidate_code.startswith(prefix)
        ]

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
            effective_to=self.effective_to,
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
        with open(fpath, encoding="utf-8", errors="replace") as f:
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


def _date_bounds(year: int, period: str) -> tuple[date, date]:
    """
    Matches the month mentioned in the codeset directory with appropriate
    effective time period for the codeset

    Args:
        year (int): Year
        period (str): Month passed as 'MMM'

    Returns:
        tuple[date,date]: Tuple with effective_from, effective_to dates
    """
    if period == "oct":
        return date(year - 1, 10, 1), date(year, 3, 31)
    return date(year, 4, 1), date(year, 9, 30)


def load_icd10(base_dir: str | Path = Path("data")) -> dict[str, CodeSet]:
    """
    Loads all ICD-10-CM and ICD-10-PCS order files into a dictionary.

    Args:
        base_dir (Path): Path to the data directory where all order files
        are stored with particular formatting

    Returns:
        dict[str, CodeSet]: A dictionary with key as an id used to refer to
        code set and the corresponding CodeSet object.
    """
    base_dir = Path(base_dir)
    loaded: dict[str, CodeSet] = {}
    system_map = {
        "icd10cm": "ICD-10-CM",
        "icd10pcs": "ICD-10-PCS",
    }

    for folder_key, system_name in system_map.items():
        sys_dir = base_dir / folder_key
        if not sys_dir.exists():
            continue

        for fy_dir in sorted(sys_dir.iterdir()):
            if not fy_dir.is_dir():
                continue
            match = DIR_PATTERN.match(fy_dir.name)
            if not match:
                continue

            fy_year = int(match.group(1))
            period = match.group(2)
            txt_files = sorted(fy_dir.glob("*.txt"))
            if not txt_files:
                continue

            eff_from, eff_to = _date_bounds(fy_year, period)
            version = f"FY{fy_year}-{period.upper()}"
            code_set_id = f"{folder_key}_{fy_dir.name}"

            cs = CodeSet(
                code_set_id=code_set_id,
                system=system_name,
                version=version,
                effective_from=eff_from,
                effective_to=eff_to,
            )

            for txt_file in txt_files:
                cs.parse_txt(txt_file)

            loaded[code_set_id] = cs
    return loaded


def main() -> None:
    """Runs only when this file is executed as script."""
    code_sets = load_icd10(Path("data"))
    if not code_sets:
        print("No code sets loaded.")
        return

    cs = code_sets.get("icd10cm_fy2026_oct") or next(iter(code_sets.values()))
    print(
        f"CodeSet: {cs.code_set_id} ({cs.system}, {cs.version}, {cs.effective_from} to {cs.effective_to})"
    )

    valid_dos = cs.effective_from
    invalid_dos = date(cs.effective_from.year - 1, 1, 1)
    print(f"DOS {valid_dos} valid: {cs.is_valid_on(valid_dos)}")
    print(f"DOS {invalid_dos} valid: {cs.is_valid_on(invalid_dos)}")

    code_obj = cs.get_code("E11.9") or (
        next(iter(cs._codes.values())) if cs._codes else None
    )
    if code_obj is None:
        print("No codes available in this CodeSet.")
        return

    print(f"Code: {code_obj.code} | {code_obj.description}")
    print(f"Billable: {code_obj.billable}")


if __name__ == "__main__":
    main()
