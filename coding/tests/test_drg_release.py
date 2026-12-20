"""Synthetic regression checks for the four project demo mappings."""
import csv
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from coding.grouping import rules
from coding.grouping.drg import DRGGroupingError, group_final_codes


def run_case(row):
    enc_id = row["enc_id"]
    codes = [
        SimpleNamespace(encounter_id=enc_id, code=row["principal_diagnosis"],
                        code_type="ICD-10-CM", seq=1),
        SimpleNamespace(encounter_id=enc_id, code=row["procedure"],
                        code_type="ICD-10-PCS", seq=2),
    ]
    return group_final_codes(enc_id, "final", date.fromisoformat(row["discharge_date"]),
                             "inpatient", codes)


path = Path(__file__).resolve().parents[2] / "data" / "drg_regression_cases.csv"
with path.open(encoding="utf-8-sig", newline="") as source:
    cases = list(csv.DictReader(source))


class TestDRGRelease(unittest.TestCase):
    def test_fixture(self):
        self.assertEqual(len(cases), 20)
        self.assertEqual(len({r["enc_id"] for r in cases}), 20)

    def test_boundaries(self):
        for day, expected in [
            ("2025-03-31", "FY2025-OCT"), ("2025-04-01", "FY2025-APR"),
            ("2025-09-30", "FY2025-APR"), ("2025-10-01", "FY2026-OCT"),
            ("2026-01-01", "FY2026-OCT"), ("2026-04-01", "FY2026-APR"),
        ]:
            self.assertEqual(rules.release_for(date.fromisoformat(day)), expected)

    def test_no_fallback(self):
        with patch.dict(rules.RULES_BY_VERSION, {}, clear=True):
            with self.assertRaisesRegex(DRGGroupingError, "rules are unavailable"):
                run_case(cases[0])

    def test_version_from_selected_rules(self):
        # A test-only sentinel verifies dispatch without asserting real FY2026 data.
        row = dict(cases[0], discharge_date="2025-10-01")
        key = (row["principal_diagnosis"], row["procedure"])
        with patch.dict(rules.RULES_BY_VERSION, {"FY2026-OCT": {key: "TEST"}}):
            result = run_case(row)
            self.assertEqual((result.drg_code, result.drg_version), ("TEST", "FY2026-OCT"))

    def test_legacy_lookup(self):
        self.assertEqual(rules.lookup_drg(" i21.02 ", "027034z", date(2025, 5, 15)), "322")
        with self.assertRaisesRegex(ValueError, "No matching"):
            rules.lookup_drg("J189", "027034Z", date(2025, 5, 15))


def case_test(row):
    def check(self):
        result = run_case(row)
        self.assertEqual(result.enc_id, row["enc_id"])
        self.assertEqual(result.drg_code, row["expected_drg"])
        self.assertEqual(result.drg_version, row["expected_version"])
        self.assertIsNotNone(result.grouped_at)
    return check


for case in cases:
    setattr(TestDRGRelease, "test_case_" + case["enc_id"], case_test(case))
