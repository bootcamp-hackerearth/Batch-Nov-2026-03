from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Iterable, Optional

DIR_PATTERN = re.compile(r"^fy(20\d{2})_(apr|oct)$")

__all__ = [
    "DRGCode",
    "DRGSet",
    "InvalidForDOS",
    "load_drg",
]


class InvalidForDOS(ValueError):
    """Raises when date of service doesn't fall within effective dates."""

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
            f"DRG code {code} is not valid on DOS {dos.isoformat()} "
            f"(valid range: {effective_from.isoformat()} to {effective_to.isoformat()})"
        )


@dataclass
class DRGSet:
    drg_code_set_id: str
    version: str
    effective_from: date
    effective_to: date
    _codes: dict[str, DRGCode] = field(default_factory=dict, repr=False, compare=False)

    @staticmethod
    def date_bounds(year: int, period: str) -> tuple[date, date]:
        """Returns (effective_from, effective_to) for a fiscal year period."""
        if period == "oct":
            return date(year - 1, 10, 1), date(year, 3, 31)
        return date(year, 4, 1), date(year, 9, 30)

    @staticmethod
    def _parse_weight(value: str) -> Optional[float]:
        """Parses a relative weight string, returning None for '.' or blank."""
        cleaned = value.strip()
        if not cleaned or cleaned == ".":
            return None
        return float(cleaned)

    @staticmethod
    def _split_text_row(line: str) -> list[str]:
        """Splits a tab-delimited text row while respecting double-quoted fields."""
        fields: list[str] = []
        current: list[str] = []
        in_quotes = False
        i = 0
        length = len(line)

        while i < length:
            ch = line[i]
            if ch == '"':
                if in_quotes and i + 1 < length and line[i + 1] == '"':
                    current.append('"')
                    i += 2
                    continue
                in_quotes = not in_quotes
            elif ch == "\t" and not in_quotes:
                fields.append("".join(current).strip())
                current = []
            else:
                current.append(ch)
            i += 1

        fields.append("".join(current).strip())
        return fields

    def is_valid_on(self, dos: date) -> bool:
        """Checks whether the given date of service falls within this DRGSet."""
        return self.effective_from <= dos <= self.effective_to

    def add_code(
        self,
        code: str,
        description: str,
        mdc: str,
        drg_type: str,
        weight: Optional[float],
    ) -> DRGCode:
        """Creates a DRGCode inheriting set metadata and stores it in _codes."""
        item = DRGCode(
            drg_code_set_id=self.drg_code_set_id,
            version=self.version,
            effective_from=self.effective_from,
            effective_to=self.effective_to,
            code=code,
            description=description,
            MDC=mdc,
            Type=drg_type,
            Weight=weight,
        )
        self._codes[code] = item
        return item

    def parse_txt(self, fpath: Path) -> dict[str, DRGCode]:
        """Parses an MS-DRG Table 5 tab-delimited text file into _codes."""
        with open(fpath, encoding="utf-8-sig", errors="replace") as f:
            raw_lines = [line.rstrip("\r\n") for line in f]

        header_idx: Optional[int] = None
        headers: list[str] = []
        for idx, line in enumerate(raw_lines):
            cells = self._split_text_row(line)
            if cells and cells[0] == "MS-DRG":
                header_idx = idx
                headers = cells
                break

        if header_idx is None:
            raise ValueError(f"Could not find MS-DRG header row in {fpath}")

        col_index = {name: i for i, name in enumerate(headers) if name}
        ms_drg_idx = col_index.get("MS-DRG", 0)
        mdc_idx = col_index.get("MDC", 3)
        type_idx = col_index.get("TYPE", 4)
        title_idx = col_index.get("MS-DRG Title", 5)
        weight_idx = col_index.get("Weights - 10% Cap Applied", 7)

        for line in raw_lines[header_idx + 1 :]:
            if not line.strip():
                continue
            cells = self._split_text_row(line)
            raw_code = cells[ms_drg_idx] if ms_drg_idx < len(cells) else ""
            if not raw_code or not raw_code.isdigit():
                continue

            mdc = cells[mdc_idx] if mdc_idx < len(cells) else ""
            drg_type = cells[type_idx] if type_idx < len(cells) else ""
            description = cells[title_idx] if title_idx < len(cells) else ""
            raw_weight = cells[weight_idx] if weight_idx < len(cells) else ""

            self.add_code(
                code=raw_code,
                description=description,
                mdc=mdc,
                drg_type=drg_type,
                weight=self._parse_weight(raw_weight),
            )

        return self._codes

    def get_code(self, code: str) -> Optional[DRGCode]:
        """Retrieves a DRGCode object by code string."""
        normalized = code.strip()
        return self._codes.get(normalized) or (
            self._codes.get(normalized.zfill(3)) if normalized.isdigit() else None
        )

    def get_code_for_dos(self, code: str, dos: date) -> Optional[DRGCode]:
        """Validates DOS against this DRGSet and returns the matching DRGCode."""
        if not self.is_valid_on(dos):
            raise InvalidForDOS(code, dos, self.effective_from, self.effective_to)
        return self.get_code(code)

    @classmethod
    def lookup_by_dos(
        cls,
        drg_sets: dict[str, DRGSet],
        code: str,
        dos: date,
    ) -> Optional[DRGCode]:
        """Looks up a DRGCode across all loaded DRGSets for a date of service."""
        for drg_set in drg_sets.values():
            if drg_set.is_valid_on(dos):
                match = drg_set.get_code(code)
                if match is not None:
                    return match
        return None

    def display_codes(self, limit: int = 10) -> None:
        """Displays DRG codes in this set up to the given limit."""
        for item in list(self._codes.values())[:limit]:
            print(
                f"{item.code}\t{item.MDC}\t{item.Type}\t{item.Weight}\t{item.description}"
            )


@dataclass(kw_only=True)
class DRGCode(DRGSet):
    code: str
    description: str
    MDC: str
    Type: str
    Weight: Optional[float]

    def has_weight(self) -> bool:
        return self.Weight is not None

    def is_surgical(self) -> bool:
        return self.Type.upper() == "SURG"

    def is_medical(self) -> bool:
        return self.Type.upper() == "MED"


def load_drg(
    base_dir: str | Path = Path("data"),
    periods: Optional[Iterable[str]] = None,
) -> dict[str, DRGSet]:
    """
    Loads MS-DRG text files under data/ms-drg/fy202{5,6,7}_{apr,oct}/*.txt.
    Skips missing/empty folders automatically, and optionally filters by `periods`
    (e.g. {"fy2025_apr"}).
    """
    base_dir = Path(base_dir)
    loaded: dict[str, DRGSet] = {}
    drg_dir = base_dir / "ms-drg"
    if not drg_dir.exists():
        return loaded

    allowed = set(periods) if periods is not None else None

    for fy_dir in sorted(drg_dir.iterdir()):
        if not fy_dir.is_dir():
            continue
        if allowed is not None and fy_dir.name not in allowed:
            continue
        match = DIR_PATTERN.match(fy_dir.name)
        if not match:
            continue

        fy_year = int(match.group(1))
        period = match.group(2)
        txt_files = sorted(fy_dir.glob("*.txt"))
        if not txt_files:
            continue

        eff_from, eff_to = DRGSet.date_bounds(fy_year, period)
        version = f"FY{fy_year}_{period.upper()}"
        drg_code_set_id = f"drg_{fy_dir.name}"

        drg_set = DRGSet(
            drg_code_set_id=drg_code_set_id,
            version=version,
            effective_from=eff_from,
            effective_to=eff_to,
        )

        for txt_file in txt_files:
            drg_set.parse_txt(txt_file)

        loaded[drg_code_set_id] = drg_set

    return loaded


def main() -> None:
    """Runs verification when executed directly as a script."""
    drg_sets = load_drg(Path("data"))
    if not drg_sets:
        print("No DRG code sets found under data/ms-drg/fy202*_{apr,oct}/*.txt")
        return

    print(f"Loaded DRG sets: {list(drg_sets.keys())}")
    ds = drg_sets.get("drg_fy2025_apr") or next(iter(drg_sets.values()))
    print(
        f"Active DRGSet: {ds.drg_code_set_id} "
        f"({ds.version}, {ds.effective_from} to {ds.effective_to}, {len(ds._codes)} codes)"
    )

    valid_dos = date(2025, 5, 15)
    invalid_dos = date(2025, 10, 15)
    print(f"DOS {valid_dos} valid: {ds.is_valid_on(valid_dos)}")
    print(f"DOS {invalid_dos} valid: {ds.is_valid_on(invalid_dos)}")

    code_obj = DRGSet.lookup_by_dos(drg_sets, "001", valid_dos)
    assert code_obj is not None
    assert code_obj.effective_from == ds.effective_from
    assert code_obj.effective_to == ds.effective_to
    assert DRGSet.lookup_by_dos(drg_sets, "001", invalid_dos) is None

    print(
        f"Code: {code_obj.code} | MDC={code_obj.MDC} | Type={code_obj.Type} | "
        f"Weight={code_obj.Weight} | {code_obj.description}"
    )
    ds.display_codes(limit=5)


if __name__ == "__main__":
    main()
