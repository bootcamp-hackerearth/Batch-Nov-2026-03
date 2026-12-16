
from __future__ import annotations

import csv
import math
import re
import io
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Iterable, Optional


DIR_PATTERN = re.compile(r"^fy(202[567])_(apr|oct)$")

__all__ = [
    "DRGCode",
    "DRGSet",
    "InvalidForDOS",
    "load_drg",
]


class InvalidForDOS(ValueError):
    """Raised when a date falls outside the reference validity period."""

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
            f"(valid range: {effective_from.isoformat()} "
            f"to {effective_to.isoformat()})"
        )


@dataclass
class DRGSet:

    drg_code_set_id: str
    version: str
    effective_from: date
    effective_to: date

    _codes: dict[str, DRGCode] = field(
        default_factory=dict,
        repr=False,
        compare=False
    )

    @staticmethod
    def date_bounds(year: int, period: str) -> tuple[date, date]:
        """Return effective dates for a fiscal year period."""

        if period == "oct":
            return date(year - 1, 10, 1), date(year, 3, 31)

        if period == "apr":
            return date(year, 4, 1), date(year, 9, 30)

        raise ValueError(f"Unsupported reference period: {period}")

    @staticmethod
    def _parse_weight(value: str) -> Optional[float]:
        """Parse a relative weight and validate its value."""

        cleaned = value.strip()

        if not cleaned or cleaned == ".":
            return None

        weight = float(cleaned)

        if not math.isfinite(weight) or weight < 0:
            raise ValueError(f"Invalid relative weight: {value}")

        return weight

    @staticmethod
    def _split_text_row(line: str) -> list[str]:
        """Split a tab-delimited row while respecting quoted fields."""

        return [
            cell.strip()
            for cell in next(csv.reader([line], delimiter="\t"))
        ]

    def is_valid_on(self, dos: date) -> bool:
        """Check whether a date falls within the reference period."""

        return self.effective_from <= dos <= self.effective_to

    def add_code(
        self,
        code: str,
        description: str,
        mdc: str,
        drg_type: str,
        weight: Optional[float],
    ) -> DRGCode:
        """Create and store a DRG reference code."""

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
        """Parse and validate an MS-DRG reference file."""

        required_headers = {
            "MS-DRG",
            "MDC",
            "TYPE",
            "MS-DRG Title",
            "Weights - 10% Cap Applied",
        }

        parsed_codes = {}

        raw_data = fpath.read_bytes()

        try:
            decoded_data = raw_data.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded_data = raw_data.decode("cp1252")

        with io.StringIO(decoded_data, newline="") as f:

            reader = csv.reader(f, delimiter="\t")

            headers = None
            title_parts = []


            for row in reader:

                cells = [
                    " ".join(cell.split())
                    for cell in row
                ]

                if cells and cells[0] == "MS-DRG":
                    headers = cells
                    break

                title_parts.extend(cells)

            if headers is None:
                raise ValueError(
                    f"Could not find MS-DRG header in {fpath}"
                )

            title = " ".join(title_parts)

            expected_year = self.version[2:6]

            actual_year = re.search(
                r"\bFY\s*(20\d{2})\b",
                title,
                re.IGNORECASE
            )

            if actual_year is None:
                raise ValueError(
                    f"Fiscal year missing in reference file: {fpath}"
                )

            if actual_year.group(1) != expected_year:
                raise ValueError(
                    f"Reference version mismatch: "
                    f"expected FY{expected_year}, "
                    f"found FY{actual_year.group(1)}"
                )

            missing_headers = required_headers - set(headers)

            if missing_headers:
                raise ValueError(
                    f"Missing required columns: "
                    f"{sorted(missing_headers)}"
                )

            col_index = {
                name: i
                for i, name in enumerate(headers)
            }

            for row in reader:

                if not row or not row[0].strip().isdigit():
                    continue

                if len(row) != len(headers):
                    raise ValueError(
                        f"Invalid column count near line "
                        f"{reader.line_num} in {fpath}"
                    )

                code = row[
                    col_index["MS-DRG"]
                ].strip().zfill(3)

                if len(code) != 3:
                    raise ValueError(
                        f"Invalid DRG code: {code}"
                    )

                if code in parsed_codes or code in self._codes:
                    raise ValueError(
                        f"Duplicate DRG code: {code}"
                    )

                description = row[
                    col_index["MS-DRG Title"]
                ].strip()

                if not description:
                    raise ValueError(
                        f"Missing description for DRG {code}"
                    )

                mdc = row[
                    col_index["MDC"]
                ].strip()

                drg_type = row[
                    col_index["TYPE"]
                ].strip()

                raw_weight = row[
                    col_index["Weights - 10% Cap Applied"]
                ]

                weight = self._parse_weight(raw_weight)

                parsed_codes[code] = DRGCode(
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

            if not parsed_codes:
                raise ValueError(
                    f"No DRG codes found in {fpath}"
                )

        self._codes.update(parsed_codes)

        return self._codes

    def get_code(self, code: str) -> Optional[DRGCode]:
        """Retrieve a DRG reference code."""

        normalized = code.strip()

        return self._codes.get(normalized) or (
            self._codes.get(normalized.zfill(3))
            if normalized.isdigit()
            else None
        )

    def get_code_for_dos(
        self,
        code: str,
        dos: date
    ) -> Optional[DRGCode]:
        """Retrieve a code after validating the applicable date."""

        if not self.is_valid_on(dos):
            raise InvalidForDOS(
                code,
                dos,
                self.effective_from,
                self.effective_to
            )

        return self.get_code(code)

    @classmethod
    def lookup_by_dos(
        cls,
        drg_sets: dict[str, DRGSet],
        code: str,
        dos: date,
    ) -> Optional[DRGCode]:
        """Find a DRG code in the applicable reference set."""

        for drg_set in drg_sets.values():

            if drg_set.is_valid_on(dos):

                match = drg_set.get_code(code)

                if match is not None:
                    return match

        return None

    def display_codes(self, limit: int = 10) -> None:
        """Display sample reference codes."""

        for item in list(self._codes.values())[:limit]:

            print(
                f"{item.code}\t"
                f"{item.MDC}\t"
                f"{item.Type}\t"
                f"{item.Weight}\t"
                f"{item.description}"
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
    Load MS-DRG reference files from fiscal year folders.

    Missing folders and folders awaiting verification are skipped.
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

        eff_from, eff_to = DRGSet.date_bounds(
            fy_year,
            period
        )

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
    """Verify all available DRG reference sets dynamically."""

    drg_sets = load_drg(Path("data"))

    if not drg_sets:
        print("No verified DRG reference sets found.")
        return

    print(f"Loaded DRG sets: {list(drg_sets.keys())}")

    total_codes = 0

    for set_id, ds in drg_sets.items():

        print("\n" + "=" * 60)

        print(f"DRG Code Set: {set_id}")
        print(f"Version: {ds.version}")
        print(f"Effective from: {ds.effective_from}")
        print(f"Effective to: {ds.effective_to}")
        print(f"Total codes: {len(ds._codes)}")

        total_codes += len(ds._codes)

        assert ds.is_valid_on(ds.effective_from)
        assert ds.is_valid_on(ds.effective_to)

        code_obj = ds.get_code("001")

        if code_obj is not None:

            print(
                f"Sample DRG: {code_obj.code} | "
                f"Weight: {code_obj.Weight}"
            )

        print("\nSample reference codes:")

        ds.display_codes(limit=5)

    print("\n" + "=" * 60)
    print(f"Total reference sets: {len(drg_sets)}")
    print(f"Total DRG codes: {total_codes}")
    print("DRG reference verification completed.")


if __name__ == "__main__":
    main()
