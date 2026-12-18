from pathlib import Path
import hashlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from gimp_preview import compose_gimp
from stress_preview import digest, measure, scene


class StressTests(unittest.TestCase):
    def test_strips_and_full_canvas_match(self):
        size = (109, 137)
        layers = scene(*size)
        with compose_gimp(size, layers) as image:
            reference = hashlib.sha256(image.tobytes()).hexdigest()
        with patch("gimp_preview._BAND_PIXELS", size[0] * 5):
            with compose_gimp(size, layers) as image:
                self.assertEqual(digest(image), reference)

    @unittest.skipUnless(sys.platform in ("linux", "win32"), "Linux/Windows")
    def test_detects_nonrepeatable_result(self):
        with patch("stress_preview.digest", side_effect=["one", "two"]):
            result = measure((48, 36), 2)
        self.assertFalse(result["repeatable"])
        self.assertGreater(result["peak_bytes"], 0)
        self.assertEqual(len(result["runs"]), 2)
