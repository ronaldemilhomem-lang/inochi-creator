"""Fixture verification against BASE.lock (Q01)."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import fixtures


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        (self.dir / "A.inx").write_bytes(b"model")
        (self.dir / "B.inx").write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:x\n")
        self.lock = {"test_fixtures": {"source": "s", "commit": "c", "license": "CC-BY-4.0", "attribution": "a", "files": {
            "A.inx": {"sha256": hashlib.sha256(b"model").hexdigest(), "bytes": 5},
            "B.inx": {"sha256": "0" * 64, "bytes": 1},
            "C.inx": {"sha256": "0" * 64, "bytes": 1}}}}

    def test_states_and_protection(self):
        report = fixtures.verify(self.dir, self.lock, protect=True)
        states = {f["file"]: f["state"] for f in report["files"]}
        self.assertEqual(states, {"A.inx": "verified", "B.inx": "lfs_pointer_not_downloaded", "C.inx": "missing"})
        self.assertFalse(report["all_verified"])
        self.assertFalse(os.access(self.dir / "A.inx", os.W_OK) and os.geteuid() != 0)

    def test_repository_lock_lists_authorized_fixtures(self):
        lock = json.loads((ROOT / "BASE.lock").read_text(encoding="utf-8"))
        self.assertEqual(lock["test_fixtures"]["license"], "CC-BY-4.0")
        self.assertEqual(sorted(lock["test_fixtures"]["files"]), ["Aka.inx", "Midori.inx", "psd/Aka.psd", "psd/Midori.psd"])

    def test_cli_fails_when_not_all_verified(self):
        path = self.dir / "lock.json"
        path.write_text(json.dumps(self.lock), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(fixtures.main([str(self.dir), "--lock", str(path)]), 1)


if __name__ == "__main__":
    unittest.main()
