"""CMS manual examples. Expected results are held outside the production rules."""
import csv
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import unittest

from coding.grouping.drg import DRGGroupingError, group_final_codes

with (Path(__file__).resolve().parents[2] / "data" / "drg_cases.csv").open(
    encoding="utf-8-sig", newline=""
) as source:
    CASES = list(csv.DictReader(source))


def dx(code="J189", enc="DEMO", seq=1):
    return SimpleNamespace(encounter_id=enc, code_type="ICD-10-CM", code=code,
                           seq=seq, poa="Y", is_principal=(seq == 1))


class TestKnownCases(unittest.TestCase):
    def test_distinct_cases(self):
        self.assertEqual(len(CASES), 20)
        for key in ("enc_id", "principal_diagnosis"):
            self.assertEqual(len({r[key] for r in CASES}), 20)
        self.assertEqual({r["expected_drg"] for r in CASES}, {"192", "195", "203", "204"})

    def test_secondary_diagnosis_does_not_use_simple_rule(self):
        with self.assertRaises(DRGGroupingError):
            group_final_codes("DEMO", "final", date(2025, 10, 1), "inpatient",
                              [dx(), dx("I10", seq=2)])

    def test_unknown_releases(self):
        for day in (date(2025, 3, 31), date(2026, 4, 1)):
            with self.assertRaises(DRGGroupingError):
                group_final_codes("DEMO", "final", day, "inpatient", [dx()])

    def test_fiscal_boundary(self):
        for day, version in [(date(2025, 9, 30), "FY2025-APR"),
                             (date(2025, 10, 1), "FY2026-OCT")]:
            result = group_final_codes("DEMO", "final", day, "inpatient", [dx("J18.9")])
            self.assertEqual((result.drg_code, result.drg_version), ("195", version))

    def test_encounter_guards(self):
        for state, kind, item in [
            ("open", "inpatient", dx()), ("final", "outpatient", dx()),
            ("final", "inpatient", dx(enc="OTHER")), ("final", "inpatient", dx(seq=2)),
        ]:
            with self.assertRaises(DRGGroupingError):
                group_final_codes("DEMO", state, date(2025, 10, 1), kind, [item])


def known_case(row):
    def check(self):
        enc_id = row["enc_id"]
        day = date.fromisoformat(row["discharge_date"])
        item = dx(row["principal_diagnosis"], enc_id)
        result = group_final_codes(enc_id, "final", day, "inpatient", [item])
        self.assertEqual(result.enc_id, enc_id)
        self.assertEqual(result.drg_code, row["expected_drg"])
        self.assertEqual(result.drg_version, row["expected_version"])
    return check


for row in CASES:
    setattr(TestKnownCases, "test_t05_" + row["enc_id"], known_case(row))
