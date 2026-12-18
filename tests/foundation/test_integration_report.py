"""A zero process exit or green summary must not hide incomplete integration evidence."""
import copy
import hashlib
import json
import tempfile
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from run_integration_tests import CASE_IDS, TRACKING_IDS, read_suite, suite_failures


def valid():
    return {"stage": "Q03", "result": "aprovado", "passed": len(CASE_IDS), "failed": 0,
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
        return {"stage": "Q03", "result": "aprovado", "increment": "rastreio", "passed": len(TRACKING_IDS), "failed": 0,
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


class ReportIntegrity(unittest.TestCase):
    def test_bad_case_shapes(self):
        for bad in (None, 1, {}, {"id": []}, {"id": None}):
            report = valid()
            report["cases"][0] = bad
            self.assertTrue(suite_failures(report))

    def test_wrong_stage_or_increment(self):
        r = valid()
        r["stage"] = "Q02"
        self.assertTrue(suite_failures(r))
        r = TrackingReport().valid()
        del r["increment"]
        self.assertTrue(suite_failures(r, TRACKING_IDS, native=False))

    def test_invalid_counters(self):
        for value in (False, 0.0, "0", None):
            r = valid()
            r["failed"] = value
            self.assertTrue(suite_failures(r))
            r = valid()
            r["cases"][0]["native_live_after"] = value
            self.assertTrue(suite_failures(r))
        r = valid()
        r["passed"] = float(len(CASE_IDS))
        self.assertTrue(suite_failures(r))

    def test_damaged_report_preserves_other_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.json"
            raw = json.dumps(valid()).encode()
            path.write_bytes(raw)
            for bad in (None, b"{", b"\xff", b"[]", b'{"passed":0,"passed":12}', b'{"ms":NaN}'):
                report = {"failures": []}
                read_suite(path, report, "suite", CASE_IDS, True)
                self.assertFalse(report["failures"])
                self.assertEqual(report["suite_sha256"]["suite"], hashlib.sha256(raw).hexdigest())
                tracker = path.with_name("rastreio.json")
                if bad is not None:
                    tracker.write_bytes(bad)
                read_suite(tracker, report, "tracking_suite", TRACKING_IDS, False)
                self.assertTrue(report["failures"])
                self.assertIsNone(report["tracking_suite"])
                self.assertEqual(report["suite"], valid())
                json.dumps(report, allow_nan=False)
