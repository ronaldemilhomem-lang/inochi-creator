"""Q07: warning triage must remain narrow and metadata must not run build hooks."""
import hashlib
import json
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import static_analysis as sa


class DiagnosticPolicy(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.file = self.root / ".deps/vendor/old.d"
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(b"old source\n")
        self.row = {"file": ".deps/vendor/old.d", "line": 3, "kind": "Deprecation", "message": "old API"}
        self.policy = {"d_known": [{**self.row, "sha256": hashlib.sha256(self.file.read_bytes()).hexdigest(),
                                    "max_per_target": 1, "finding": "KNOWN"}]}

    def test_exact_reviewed_warning_is_visible_and_accepted(self):
        result = sa.review_d([self.row], self.policy, self.root)
        self.assertTrue(result[0]["reviewed"])
        self.assertEqual(result[0]["message"], "old API")

    def test_changed_vendor_source_invalidates_previous_review(self):
        self.file.write_bytes(b"changed source\n")
        self.assertFalse(sa.review_d([self.row], self.policy, self.root)[0]["reviewed"])

    def test_changed_location_kind_or_message_is_not_ignored(self):
        for patch in ({"line": 4}, {"kind": "Error"}, {"message": "new issue"}, {"file": "source/old.d"}):
            self.assertFalse(sa.review_d([{**self.row, **patch}], self.policy, self.root)[0]["reviewed"])

    def test_increased_warning_count_is_not_ignored(self):
        self.assertTrue(all(not row["reviewed"] for row in sa.review_d([self.row, self.row], self.policy, self.root)))

    def test_windows_and_linux_paths_and_columns_are_parsed(self):
        rows, unknown = sa.d_diagnostics("C:\\work\\source\\x.d(12,7): Warning: unsafe\nError: compiler failed", Path("C:/work"))
        self.assertEqual(rows, [{"file": "source/x.d", "line": 12, "kind": "Warning", "message": "unsafe"}])
        self.assertEqual(unknown, ["Error: compiler failed"])
        self.assertEqual(sa.normalize_path("file:///C:/work/m%C3%B3dulos%20a%C3%A7%C3%A3o/x.cpp", Path("C:/work")), "módulos ação/x.cpp")


class NativeReports(unittest.TestCase):
    def test_clang_zero_exit_cannot_hide_a_structured_finding(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "x.plist"
            path.write_bytes(plistlib.dumps({"files": ["/work/native/x.cpp"], "diagnostics": [
                {"check_name": "core.NullDereference", "description": "null", "location": {"file": 0, "line": 5}}]}))
            self.assertEqual(sa.plist_diagnostics(path, Path("/work"))[0]["rule"], "core.NullDereference")

    def test_msvc_sarif_finding_and_clean_report(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "x.sarif"
            path.write_text(json.dumps({"runs": [{"results": [{"ruleId": "C6011", "message": {"text": "null"}}]}]}))
            self.assertEqual(sa.sarif_diagnostics(path)[0]["rule"], "C6011")
            path.write_text(json.dumps({"runs": [{"results": []}]}))
            self.assertEqual(sa.sarif_diagnostics(path), [])


class NativeExceptions(unittest.TestCase):
    """Q07-MSVC-TLS-01: exceção C++ exata, presa ao hash da fonte e à saída 0 do compilador."""

    def setUp(self):
        self.row = {"rule": "C4505", "file": "", "line": 382, "message": "generated", "level": "warning"}
        self.policy = {"cpp_known": [{"tool": "msvc", "source": "p/x.cpp", "rule": "C4505", "line": 382,
                                      "message": "generated", "sha256": "a" * 64, "max_per_target": 1,
                                      "finding": "KNOWN"}]}

    def review(self, rows=None, tool="msvc", sha="a" * 64, exit_code=0):
        return sa.review_cpp(rows or [self.row], self.policy, tool, "p/x.cpp", sha, exit_code)

    def test_exact_entry_is_accepted_and_stays_visible(self):
        result = self.review()
        self.assertTrue(result[0]["reviewed"])
        self.assertEqual((result[0]["finding"], result[0]["message"]), ("KNOWN", "generated"))

    def test_any_difference_keeps_the_finding_open(self):
        self.assertFalse(self.review(exit_code=2)[0]["reviewed"])        # aviso ativo sob /WX
        self.assertFalse(self.review(sha="b" * 64)[0]["reviewed"])       # fonte alterada
        self.assertFalse(self.review(tool="clang")[0]["reviewed"])
        for patch in ({"line": 381}, {"message": "other"}, {"rule": "C6011"}, {"level": "error"}):
            self.assertFalse(self.review([{**self.row, **patch}])[0]["reviewed"])
        self.assertTrue(all(not r["reviewed"] for r in self.review([self.row, self.row])))  # contagem

    def test_policy_entries_name_the_current_pilot_source(self):
        policy = json.loads(sa.POLICY.read_text(encoding="utf-8"))
        for entry in policy["cpp_known"]:
            self.assertEqual(entry["sha256"], sa.sha(ROOT / entry["source"]), entry["finding"])


class DubMetadata(unittest.TestCase):
    def description(self):
        return {"targets": [{"rootPackage": "unit", "buildSettings": {
            "sourceFiles": ["/p/a.d", "/p/a.res", "/p/library.a"], "injectSourceFiles": [],
            "dflags": [], "importPaths": ["/p/source"], "stringImportPaths": ["/p/res"],
            "versions": ["Feature"], "debugVersions": [], "options": ["betterC"],
            "preBuildCommands": ["NEVER_EXECUTE"], "libs": ["missing-library"]}}]}

    def test_metadata_preserves_language_and_imports_without_native_artifacts_or_hooks(self):
        _, command, sources = sa.dub_commands(self.description())[0]
        self.assertEqual(sources, ["/p/a.d"])
        self.assertIn("-betterC", command)
        self.assertIn("-I/p/source", command)
        self.assertIn("-J/p/res", command)
        self.assertIn("-d-version=Feature", command)
        self.assertIn("-o-", command)
        self.assertNotIn("NEVER_EXECUTE", command)
        self.assertNotIn("missing-library", command)

    def test_description_without_targets_yields_no_commands_and_reason_is_kept(self):
        # DUB 1.39 (project.d) sai 0 com "targets": [] quando a geração lança exceção.
        self.assertEqual(sa.dub_commands({"targets": []}), [])
        summary = sa.describe_summary(self.description())
        self.assertEqual((summary["targets"], summary["d_sources"]), (1, {"unit": 1}))
        self.assertEqual(sa.describe_summary({"targets": []})["targets"], 0)

    def test_describe_json_is_separated_from_trailing_dub_warnings(self):
        description, messages = sa.parse_describe('\n{"targets": [1]}\nWarning: copy failed\n\n')
        self.assertEqual((description, messages), ({"targets": [1]}, ["Warning: copy failed"]))
        with self.assertRaises(ValueError):
            sa.parse_describe("Error before JSON {}")

    def test_missing_copy_files_point_to_the_package_prebuild(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            (base / "libs").mkdir()
            (base / "libs/ok.dll").write_bytes(b"x")
            package = {"name": "imgui", "path": str(base), "active": True,
                       "copyFiles": ["libs/ok.dll", "libs/SDL2.dll", "libs/*.pdb"],
                       "preBuildCommands": ["cmake -S deps -B deps/build", "cmake --build deps/build"]}
            inactive = {**package, "name": "off", "active": False}
            pending = sa.missing_copy_files({"packages": [package, inactive]})
            self.assertEqual(pending, [{"name": "imgui", "path": str(base), "missing": ["libs/SDL2.dll"],
                                        "preBuildCommands": package["preBuildCommands"]}])
            package["preBuildCommands"] = ["cmake -S $PACKAGE_DIR/deps"]
            with self.assertRaises(ValueError):
                sa.missing_copy_files({"packages": [package]})
            (base / "libs/SDL2.dll").write_bytes(b"x")
            self.assertEqual(sa.missing_copy_files({"packages": [package]}), [])

    def test_unexpected_output_flags_fail_closed(self):
        description = self.description()
        description["targets"][0]["buildSettings"]["dflags"] = ["-of=editor"]
        with self.assertRaises(ValueError):
            sa.dub_commands(description)
