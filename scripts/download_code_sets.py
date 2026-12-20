"""Download, extract, rename, and format CMS ICD-10 and MS-DRG files for any year."""

from __future__ import annotations

import argparse
import csv
import io
import zipfile
from pathlib import Path
from typing import Optional

from coding.reference.cms_client import CodeSetFetchError, fetch_cms_release
from coding.reference.drg_loader import load_drg
from coding.reference.load_code_sets import load_icd10

CMS_RELEASE_URLS: dict[tuple[str, int, str], str] = {
    (
        "icd10cm",
        2025,
        "oct",
    ): "https://www.cms.gov/files/zip/2025-code-descriptions-tabular-order.zip",
    (
        "icd10cm",
        2026,
        "oct",
    ): "https://www.cms.gov/files/zip/2026-code-descriptions-tabular-order.zip",
    (
        "icd10pcs",
        2025,
        "oct",
    ): "https://www.cms.gov/files/zip/2025-icd-10-pcs-order-file.zip",
    (
        "icd10pcs",
        2026,
        "oct",
    ): "https://www.cms.gov/files/zip/2026-icd-10-pcs-order-file.zip",
    (
        "ms-drg",
        2025,
        "apr",
    ): "https://www.cms.gov/files/zip/fy-2025-ipps-final-rule-table-5.zip",
    (
        "ms-drg",
        2026,
        "oct",
    ): "https://www.cms.gov/files/zip/fy-2026-ipps-final-rule-table-5.zip",
}

MSDRG_HEADERS = [
    "MS-DRG",
    "Post-Acute DRG",
    "Special Pay DRG",
    "MDC",
    "TYPE",
    "MS-DRG Title",
    "Weights - Before Cap",
    "Weights - 10% Cap Applied",
    "Geometric mean LOS",
    "Arithmetic mean LOS",
]


def _decode_bytes(payload: bytes) -> str:
    """Decode bytes from UTF-8 (with optional BOM) or CP1252."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    return payload.decode("utf-8", errors="replace")


def _extract_from_zip(payload: bytes, system: str) -> tuple[str, bytes]:
    """Extract the matching order or Table 5 file from a ZIP archive."""
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names = [n for n in archive.namelist() if not n.endswith("/")]
        if system in ("icd10cm", "icd10pcs"):
            matches = [
                n
                for n in names
                if "order" in Path(n).name.lower() and n.lower().endswith(".txt")
            ]
        else:
            matches = [
                n
                for n in names
                if "table" in Path(n).name.lower()
                and "5" in Path(n).name.lower()
                and Path(n).suffix.lower() in (".txt", ".csv")
            ]
            if not matches:
                matches = [
                    n for n in names if Path(n).suffix.lower() in (".txt", ".csv")
                ]

        if not matches:
            raise CodeSetFetchError(
                f"No matching source file found inside ZIP for {system}: {names}"
            )
        chosen = sorted(matches)[0]
        return chosen, archive.read(chosen)


def format_icd10_order_text(raw_text: str) -> str:
    """Normalize ICD-10-CM/PCS text into strict fixed-width order file format."""
    formatted_lines: list[str] = []
    seq = 1
    for line in raw_text.splitlines():
        stripped = line.rstrip("\r\n")
        if not stripped.strip():
            continue
        if len(stripped) >= 77 and stripped[14:15] in ("0", "1"):
            formatted_lines.append(stripped)
            seq += 1
            continue

        # Convert delimited (CSV, TSV, pipe) row into fixed-width order line
        delimiter = "\t" if "\t" in stripped else ("|" if "|" in stripped else ",")
        parts = next(csv.reader([stripped], delimiter=delimiter))
        if not parts:
            continue
        code = parts[0].strip().replace(".", "").upper()
        if not code or code.lower() in ("code", "icd10"):
            continue
        bill_raw = parts[1].strip().lower() if len(parts) > 1 else "1"
        bill_flag = "1" if bill_raw in ("1", "true", "yes", "y") else "0"
        short_desc = (parts[2].strip() if len(parts) > 2 else "")[:60]
        long_desc = (parts[3].strip() if len(parts) > 3 else short_desc) or short_desc
        if not short_desc:
            short_desc = long_desc[:60]
        formatted_lines.append(
            f"{seq:05d} {code:<7} {bill_flag} {short_desc:<60} {long_desc}"
        )
        seq += 1

    return "\n".join(formatted_lines) + ("\n" if formatted_lines else "")


def format_msdrg_table5_text(raw_text: str, is_csv: bool = False) -> str:
    """Normalize MS-DRG Table 5 into UTF-8 tab-delimited text for DRGSet.parse_txt."""
    lines = [line.rstrip("\r\n") for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return ""

    rows: list[list[str]] = []
    if is_csv:
        rows = [row for row in csv.reader(lines)]
    else:
        rows = [line.split("\t") for line in lines]

    header_idx: Optional[int] = None
    for idx, cells in enumerate(rows):
        first = cells[0].strip() if cells else ""
        if first.upper().startswith("MS-DRG"):
            header_idx = idx
            break

    if header_idx is not None:
        raw_header = [c.strip() for c in rows[header_idx]]
        col_map = {h.lower(): i for i, h in enumerate(raw_header) if h}
        ms_idx = col_map.get("ms-drg", 0)
        pa_idx = next((i for k, i in col_map.items() if "post-acute" in k), 1)
        sp_idx = next((i for k, i in col_map.items() if "special pay" in k), 2)
        mdc_idx = col_map.get("mdc", 3)
        type_idx = col_map.get("type", 4)
        title_idx = next((i for k, i in col_map.items() if "title" in k), 5)
        w_before_idx = next((i for k, i in col_map.items() if "before cap" in k), 6)
        w_cap_idx = next(
            (i for k, i in col_map.items() if "10% cap" in k), w_before_idx
        )
        glos_idx = next((i for k, i in col_map.items() if "geometric" in k), 8)
        alos_idx = next((i for k, i in col_map.items() if "arithmetic" in k), 9)

        out_lines = ["\t".join(MSDRG_HEADERS)]
        for cells in rows[header_idx + 1 :]:
            code = cells[ms_idx].strip() if ms_idx < len(cells) else ""
            if not code or not code.isdigit():
                continue
            normalized = [
                code.zfill(3),
                cells[pa_idx].strip() if pa_idx < len(cells) else "No",
                cells[sp_idx].strip() if sp_idx < len(cells) else "No",
                cells[mdc_idx].strip() if mdc_idx < len(cells) else "",
                cells[type_idx].strip() if type_idx < len(cells) else "",
                cells[title_idx].strip() if title_idx < len(cells) else "",
                cells[w_before_idx].strip() if w_before_idx < len(cells) else ".",
                cells[w_cap_idx].strip() if w_cap_idx < len(cells) else ".",
                cells[glos_idx].strip() if glos_idx < len(cells) else ".",
                cells[alos_idx].strip() if alos_idx < len(cells) else ".",
            ]
            out_lines.append("\t".join(normalized))
        return "\n".join(out_lines) + "\n"

    # Fallback when header omitted: assume 5-column (MS-DRG, MDC, TYPE, Title, Weight)
    out_lines = ["\t".join(MSDRG_HEADERS)]
    for cells in rows:
        code = cells[0].strip() if cells else ""
        if not code or not code.isdigit():
            continue
        mdc = cells[1].strip() if len(cells) > 1 else ""
        drg_type = cells[2].strip() if len(cells) > 2 else ""
        title = cells[3].strip() if len(cells) > 3 else ""
        weight = cells[4].strip() if len(cells) > 4 else "."
        out_lines.append(
            "\t".join(
                [
                    code.zfill(3),
                    "No",
                    "No",
                    mdc,
                    drg_type,
                    title,
                    weight,
                    weight,
                    ".",
                    ".",
                ]
            )
        )
    return "\n".join(out_lines) + "\n"


def target_path_for(
    system: str,
    year: int,
    period: str,
    data_dir: Path,
) -> Path:
    """Return canonical directory and filename for load_icd10 or load_drg."""
    folder = f"fy{year}_{period}"
    if system == "icd10cm":
        return data_dir / "icd10cm" / folder / f"icd10cm_order_{year}.txt"
    if system == "icd10pcs":
        return data_dir / "icd10pcs" / folder / f"icd10pcs_order_{year}.txt"
    if system == "ms-drg":
        return data_dir / "ms-drg" / folder / f"msdrg_table5_{year}_{period}.txt"
    raise ValueError(f"Unsupported system: {system!r}")


def download_and_prepare_code_set(
    system: str,
    year: int,
    period: str,
    data_dir: Path = Path("data"),
    url: Optional[str] = None,
    timeout: float = 30.0,
) -> tuple[Path, int]:
    """Download, rename, format, save, and parse-verify one code set."""
    resolved_url = url or CMS_RELEASE_URLS.get((system, year, period))
    if not resolved_url:
        raise CodeSetFetchError(
            f"No catalog URL configured for ({system}, {year}, {period}); pass --url."
        )

    payload = fetch_cms_release(resolved_url, timeout=timeout)
    source_name = resolved_url.split("?")[0]
    if payload[:2] == b"PK":
        source_name, payload = _extract_from_zip(payload, system)

    raw_text = _decode_bytes(payload)
    if system in ("icd10cm", "icd10pcs"):
        formatted = format_icd10_order_text(raw_text)
    else:
        is_csv = source_name.lower().endswith(".csv")
        formatted = format_msdrg_table5_text(raw_text, is_csv=is_csv)

    dest = target_path_for(system, year, period, data_dir)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(formatted)

    period_key = f"fy{year}_{period}"
    if system in ("icd10cm", "icd10pcs"):
        loaded = load_icd10(data_dir)
        cs = loaded.get(f"{system}_{period_key}")
        count = len(cs._codes) if cs is not None else 0
    else:
        loaded_drg = load_drg(data_dir, periods={period_key})
        ds = loaded_drg.get(f"drg_{period_key}")
        count = len(ds._codes) if ds is not None else 0

    if count == 0:
        raise ValueError(f"Parser loaded 0 codes from formatted file {dest}")
    return dest, count


def main() -> None:
    """CLI entry point for downloading and formatting code sets."""
    parser = argparse.ArgumentParser(
        description="Download, rename, format, and verify ICD-10/MS-DRG code sets."
    )
    parser.add_argument(
        "--system",
        required=True,
        choices=["icd10cm", "icd10pcs", "ms-drg", "all"],
        help="Target code system.",
    )
    parser.add_argument("--year", required=True, type=int, help="Fiscal year (YYYY).")
    parser.add_argument(
        "--period",
        required=True,
        choices=["oct", "apr"],
        help="Fiscal period (oct or apr).",
    )
    parser.add_argument(
        "--url", default=None, help="Optional override archive/file URL."
    )
    parser.add_argument("--data-dir", default="data", help="Root data directory.")
    parser.add_argument("--timeout", default=30.0, type=float, help="HTTP timeout (s).")
    args = parser.parse_args()

    systems = (
        ["icd10cm", "icd10pcs", "ms-drg"] if args.system == "all" else [args.system]
    )
    for sys_name in systems:
        dest, count = download_and_prepare_code_set(
            system=sys_name,
            year=args.year,
            period=args.period,
            data_dir=Path(args.data_dir),
            url=args.url,
            timeout=args.timeout,
        )
        print(f"Saved {dest} ({count:,} codes verified)")


if __name__ == "__main__":
    main()
