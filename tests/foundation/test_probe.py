"""Ensure that diagnostics and a successful command cannot approve a release."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import baseline_probe


class BaselineProbeTests(unittest.TestCase):
    def invoke(self, root, build=False, tools_available=False):
        output = root / "probe.json"
        args = ["baseline_probe.py", "--output", str(output)] + (["--build"] if build else [])
        with patch.object(baseline_probe, "ROOT", root), \
             patch.object(sys, "argv", args), \
             patch.object(baseline_probe, "run_version", return_value={"available": tools_available}), \
             patch.object(baseline_probe.platform, "system", return_value="Linux"), \
             patch.object(baseline_probe.platform, "platform", return_value="Linux-test-fixture"), \
             patch.object(baseline_probe.platform, "machine", return_value="x86_64"), \
             patch.object(baseline_probe.subprocess, "run", return_value=SimpleNamespace(returncode=0)), \
             contextlib.redirect_stdout(io.StringIO()):
            code = baseline_probe.main()
        return code, json.loads(output.read_text(encoding="utf-8"))

    def workspace(self, directory):
        root = Path(directory)
        (root / "dub.sdl").write_text('name "fixture"\n', encoding="utf-8")
        return root

    def test_preflight_success_is_not_application_build(self):
        with tempfile.TemporaryDirectory() as directory:
            code, report = self.invoke(self.workspace(directory))
        self.assertEqual(code, 0)
        self.assertEqual(report["application_build"], "not_attempted")
        self.assertFalse(report["baseline_approved"])
        self.assertFalse(report["application_executed"])

    def test_missing_compiler_blocks_build(self):
        with tempfile.TemporaryDirectory() as directory:
            code, report = self.invoke(self.workspace(directory), build=True)
        self.assertEqual(code, 2)
        self.assertEqual(report["application_build"], "blocked")
        self.assertIn("ldc2", report["missing_tools"])
        self.assertFalse(report["baseline_approved"])

    def test_exit_zero_without_executable_is_not_compiled(self):
        with tempfile.TemporaryDirectory() as directory:
            code, report = self.invoke(self.workspace(directory), build=True, tools_available=True)
        self.assertEqual(code, 3)
        self.assertEqual(report["application_build"], "failed_no_executable")
        self.assertFalse(report["clean_windows_validated"])
        self.assertFalse(report["baseline_approved"])

    def test_pinned_build_skips_registry_and_isolates_dub_home(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.workspace(directory)
            output = root / "probe.json"
            dub_home = root / "dub-home"
            args = ["baseline_probe.py", "--build", "--pinned-dub-home", str(dub_home), "--output", str(output)]
            calls = []

            def fake_run(command, **kwargs):
                calls.append((command, kwargs.get("env") or {}))
                (root / "out").mkdir(exist_ok=True)
                (root / "out" / "inochi-creator").write_bytes(b"fixture-binary")
                return SimpleNamespace(returncode=0)

            with patch.object(baseline_probe, "ROOT", root), \
                 patch.object(sys, "argv", args), \
                 patch.dict(baseline_probe.os.environ, {"GITHUB_ACTIONS": "true"}), \
                 patch.object(baseline_probe, "run_version", return_value={"available": True}), \
                 patch.object(baseline_probe.platform, "system", return_value="Linux"), \
                 patch.object(baseline_probe.platform, "platform", return_value="Linux-test-fixture"), \
                 patch.object(baseline_probe.platform, "machine", return_value="x86_64"), \
                 patch.object(baseline_probe.subprocess, "run", side_effect=fake_run), \
                 contextlib.redirect_stdout(io.StringIO()):
                code = baseline_probe.main()
            report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        command, env = calls[-1]
        self.assertIn("--skip-registry=all", command)
        self.assertNotIn("--yes", command)
        self.assertEqual(env["DUB_HOME"], str(dub_home.resolve()))
        self.assertEqual(report["output_files"][0]["path"], "inochi-creator")
        self.assertTrue(report["pinned"])
        self.assertFalse(report["baseline_approved"])

    def test_pinned_windows_build_is_deterministic_and_uses_rc_directly(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.workspace(directory)
            output = root / "probe.json"
            args = ["baseline_probe.py", "--build", "--pinned-dub-home", str(root / "h"), "--output", str(output)]
            calls = []

            def fake_run(command, **kwargs):
                calls.append((command, kwargs.get("env") or {}))
                (root / "out").mkdir(exist_ok=True)
                (root / "out" / "inochi-creator.exe").write_bytes(b"fixture")
                return SimpleNamespace(returncode=0)

            with patch.object(baseline_probe, "ROOT", root), \
                 patch.object(sys, "argv", args), \
                 patch.dict(baseline_probe.os.environ, {"LINK": "/LTCG"}), \
                 patch.object(baseline_probe, "run_version", return_value={"available": True}), \
                 patch.object(baseline_probe.shutil, "which", return_value="C:/fixture/tool.exe"), \
                 patch.object(baseline_probe.platform, "system", return_value="Windows"), \
                 patch.object(baseline_probe.platform, "platform", return_value="Windows-test-fixture"), \
                 patch.object(baseline_probe.platform, "machine", return_value="AMD64"), \
                 patch.object(baseline_probe.subprocess, "run", side_effect=fake_run), \
                 contextlib.redirect_stdout(io.StringIO()):
                code = baseline_probe.main()
            report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][0][0], "rc.exe")
        self.assertIn("--config=win32-full", calls[-1][0])
        self.assertEqual(calls[-1][1]["CL"], "/Brepro")
        self.assertEqual(calls[-1][1]["LINK"], "/Brepro /LTCG")
        self.assertEqual(report["deterministic_flags"]["LINK"], "/Brepro /LTCG")

