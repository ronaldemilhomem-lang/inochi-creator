from pathlib import Path
import hashlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from gimp_preview import compose_gimp
from stress_preview import digest, measure, scene, trend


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

    def test_trend_excludes_warmup_and_resists_one_spike(self):
        self.assertIsNone(trend([100] * 17))
        values = [999] * 6 + [100] * 6 + [120] * 5 + [500]
        self.assertEqual(trend(values)["delta"], 20)
        self.assertEqual(trend(values)["after_warmup_max"], 500)
        self.assertEqual(trend([120] * 12 + [100] * 6)["delta"], -20)

    @unittest.skipUnless(sys.platform in ("linux", "win32"), "Linux/Windows")
    def test_retained_image_is_detected(self):
        retained = []
        def hold(image):
            retained.append(image)
            return "same"
        with patch("stress_preview.digest", side_effect=hold):
            result = measure((48, 36), 2)
        self.assertTrue(result["repeatable"])
        self.assertFalse(result["images_released"])
