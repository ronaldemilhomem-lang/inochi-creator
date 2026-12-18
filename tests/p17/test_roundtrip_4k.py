import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
import roundtrip_4k as pilot
from export_verified import validate_manifest


class RoundtripTests(unittest.TestCase):
    def test_fixture(self):
        doc = validate_manifest(pilot.scene())
        layers = doc["layers"]
        self.assertEqual((doc["width"], doc["height"], len(layers)), (3840, 2160, 12))
        self.assertEqual(sum("mask" in layer for layer in layers), 3)
        self.assertTrue(any(not layer["visible"] for layer in layers))
        self.assertTrue(any(layer["left"] < 0 for layer in layers))
        self.assertTrue(any(layer["left"]+layer["width"] > doc["width"] for layer in layers))

    def test_both_checks_required(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.psd"
            path.write_bytes(b"original")
            for pixels, preview in [(True, False), (False, True), (True, True)]:
                with patch.object(pilot, "verify_channels", return_value=dict(passed=pixels)), \
                     patch.object(pilot, "read_composite", return_value=dict(passed=preview)):
                    self.assertEqual(pilot.reopen(path, {})["passed"], pixels and preview)

    def test_changed_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.psd"
            path.write_bytes(b"original")
            with patch.object(pilot, "verify_channels"), \
                 patch.object(pilot, "read_composite", side_effect=lambda p, _: p.write_bytes(b"changed")):
                with self.assertRaisesRegex(ValueError, "mudou"):
                    pilot.reopen(path, {})
