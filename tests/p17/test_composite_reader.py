"""P17: independent checks on the embedded composite, not the layer tree."""
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from export_matrix import composite_metrics


class CompositeReaderTests(unittest.TestCase):
    def check(self, expected, got):
        return composite_metrics(Image.new("RGBA", (1, 1), expected),
                                 Image.new("RGBA", (1, 1), got))["passed"]

    def test_half_alpha_rgb_is_already_matted(self):
        self.assertTrue(self.check((255, 0, 0, 128), (255, 127, 127, 128)))
        self.assertTrue(self.check((255, 0, 0, 128), (255, 128, 127, 128)))
        self.assertFalse(self.check((255, 0, 0, 128), (255, 129, 127, 128)))
        self.assertFalse(self.check((255, 0, 0, 128), (255, 0, 0, 128)))

    def test_exact_alpha_and_opaque_colors(self):
        self.assertFalse(self.check((255, 255, 255, 128), (255, 255, 255, 129)))
        self.assertFalse(self.check((5, 6, 7, 255), (5, 6, 8, 255)))

    def test_transparent_rgb_is_irrelevant(self):
        self.assertTrue(self.check((0, 0, 0, 0), (255, 0, 99, 0)))

    def test_rgb_requires_opaque_reference(self):
        got = Image.new("RGB", (1, 1), "white")
        for alpha in (254, 255):
            expected = Image.new("RGBA", (1, 1), (255, 255, 255, alpha))
            self.assertEqual(composite_metrics(expected, got)["passed"], alpha == 255)

    def test_size_and_mode(self):
        for got in (Image.new("RGB", (2, 1)), Image.new("L", (1, 1))):
            with self.assertRaises(ValueError):
                composite_metrics(Image.new("RGBA", (1, 1)), got)
