"""A zero process exit or green summary must not hide incomplete integration evidence."""
import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from run_integration_tests import CASE_IDS, TRACKING_IDS, suite_failures


def valid():
    return {"result": "aprovado", "passed": len(CASE_IDS), "failed": 0,
            "cases": [{"id": case, "passed": True, "native_live_after": 0} for case in CASE_IDS]}


class IntegrationReport(unittest.TestCase):
    def test_complete_report_is_accepted(self):
        self.assertEqual(suite_failures(valid()), [])

    def test_absent_report_is_failure_even_if_process_exits_zero(self):
        self.assertTrue(suite_failures(None))

    def test_missing_and_duplicate_case_are_rejected(self):
        report = valid(); report["cases"].pop()
        self.assertTrue(suite_failures(report))
        report = valid(); report["cases"].append(copy.deepcopy(report["cases"][0]))
        self.assertTrue(suite_failures(report))

    def test_native_retention_is_failure_despite_green_summary(self):
        report = valid(); report["cases"][3]["native_live_after"] = 1
        self.assertTrue(suite_failures(report))

    def test_failed_case_is_not_hidden_by_summary(self):
        report = valid(); report["cases"][2]["passed"] = False
        self.assertTrue(suite_failures(report))

    def test_inconsistent_counts_are_rejected(self):
        report = valid(); report["failed"] = 1
        self.assertTrue(suite_failures(report))


class TrackingReport(unittest.TestCase):
    """Incrementos de rastreio (IR01-IR12): sem objetos nativos, mas o mesmo rigor no resumo."""

    def valid(self):
        return {"result": "aprovado", "passed": len(TRACKING_IDS), "failed": 0,
                "cases": [{"id": case, "passed": True} for case in TRACKING_IDS]}

    def test_complete(self):
        self.assertEqual(suite_failures(self.valid(), TRACKING_IDS, native=False), [])

    def test_missing_case_and_failed_case(self):
        report = self.valid(); report["cases"].pop()
        self.assertTrue(suite_failures(report, TRACKING_IDS, native=False))
        report = self.valid(); report["cases"][7]["passed"] = False
        self.assertTrue(suite_failures(report, TRACKING_IDS, native=False))

    def test_original_eight_cases_no_longer_suffice(self):
        report = self.valid()
        report["cases"] = report["cases"][:8]
        report["passed"] = 8
        self.assertTrue(suite_failures(report, TRACKING_IDS, native=False))

    def test_first_increment_ids_do_not_count(self):
        self.assertTrue(suite_failures(valid(), TRACKING_IDS, native=False))


