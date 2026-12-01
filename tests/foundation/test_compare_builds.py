"""Build comparison reports measure reproducibility and never approve (A05)."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import compare_builds


def report(**files):
    return {"application_build": "compiled", "exit_code": 0,
            "output_files": [{"path": k, "sha256": v} for k, v in files.items()]}


class CompareBuildsTests(unittest.TestCase):
    def test_identical_outputs(self):
        result = compare_builds.compare([report(a="1", b="2"), report(a="1", b="2")])
        self.assertTrue(result["bit_identical"])
        self.assertFalse(result["baseline_approved"])

    def test_different_and_missing_files_are_reported(self):
        result = compare_builds.compare([report(a="1", b="2"), report(a="9", c="3")])
        states = {f["path"]: f["state"] for f in result["files"]}
        self.assertEqual(states, {"a": "different", "b": "missing", "c": "missing"})
        self.assertFalse(result["bit_identical"])

    def test_failed_build_is_never_identical(self):
        failed = dict(report(a="1"), exit_code=2, application_build="failed")
        result = compare_builds.compare([report(a="1"), failed])
        self.assertFalse(result["all_builds_compiled"])
        self.assertFalse(result["bit_identical"])


class CompareCliTests(unittest.TestCase):
    def test_require_identical_fails_on_difference(self):
        import contextlib, io, json, tempfile
        with tempfile.TemporaryDirectory() as directory:
            first, second = Path(directory) / "1.json", Path(directory) / "2.json"
            first.write_text(json.dumps(report(a="1")), encoding="utf-8")
            second.write_text(json.dumps(report(a="2")), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(compare_builds.main([str(first), str(second)]), 0)
                self.assertEqual(compare_builds.main([str(first), str(second), "--require-identical"]), 1)
                self.assertEqual(compare_builds.main([str(first), str(first), "--require-identical"]), 0)


if __name__ == "__main__":
    unittest.main()
