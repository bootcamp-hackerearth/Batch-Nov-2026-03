from datetime import date
from typing import Any, Optional, cast


def normalize_code(code: str) -> str:
    return code.strip().replace(".", "").upper()


class MSDRGrouper:
    """Adapter for the CMS-versioned mz-drg grouper."""

    def group(
        self,
        principal_dx: str,
        secondary_diagnoses: list[str],
        procedures: list[str],
        discharge_date: date,
        *,
        diagnosis_poa: Optional[str] = None,
        secondary_poa: Optional[list[Optional[str]]] = None,
        age: Optional[int] = None,
        sex: Optional[int] = None,
        discharge_status: Optional[int] = None,
    ) -> str:
        """Group a claim with mz-drg, selecting its CMS version from discharge date."""
        year = discharge_date.year + (1 if discharge_date.month >= 10 else 0)
        month = discharge_date.month
        if discharge_date.year == 2027 and 4 <= month <= 9:
            raise ValueError("mz-drg does not provide the FY2027 April grouper version")
        if year < 2023 or year > 2027:
            raise ValueError(
                f"mz-drg has no supported DRG version for discharge date {discharge_date}"
            )
        version = ((year - 2023) * 10 + 400) + (1 if 4 <= month <= 9 else 0)
        claim: dict[str, Any] = {
            "version": version,
            "pdx": {"code": normalize_code(principal_dx)},
            "sdx": [{"code": normalize_code(code)} for code in secondary_diagnoses],
            "procedures": [{"code": normalize_code(code)} for code in procedures],
        }
        if diagnosis_poa:
            claim["pdx"]["poa"] = diagnosis_poa
        if secondary_poa:
            for item, poa in zip(claim["sdx"], secondary_poa):
                if poa:
                    item["poa"] = poa
        for key, value in (
            ("age", age),
            ("sex", sex),
            ("discharge_status", discharge_status),
        ):
            if value is not None:
                claim[key] = value
        try:
            import msdrg

            with msdrg.MsdrgGrouper() as grouper:
                result = grouper.group(cast(Any, claim))
        except (ImportError, OSError, RuntimeError) as exc:
            raise ValueError(f"Unable to initialize mz-drg grouper: {exc}") from exc
        drg_code = result.get("final_drg")
        if result.get("return_code") != "OK" or drg_code is None:
            raise ValueError(
                f"mz-drg rejected the claim: {result.get('return_code', 'unknown error')}"
            )
        return f"{int(drg_code):03d}"


def lookup_drg(
    diagnosis_code: str,
    procedure_code: str,
    discharge_date: date,
) -> str:

    return MSDRGrouper().group(diagnosis_code, [], [procedure_code], discharge_date)
