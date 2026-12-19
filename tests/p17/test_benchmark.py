import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from benchmark import composite_diff, diff, fixtures


class PsdComparisonTests(unittest.TestCase):
    def test_order_and_names_are_compared_by_position(self):
        expected = fixtures()["camadas"]
        actual = copy.deepcopy(expected)
        actual["layers"].reverse()
        self.assertIn("layer[0].name", diff(expected, actual))
        self.assertIn("layer[0].left", diff(expected, actual))

    def test_does_not_treat_fully_transparent_rgb_as_visible_change(self):
        expected = fixtures()["limites"]
        actual = copy.deepcopy(expected)
        layer = actual["layers"][0]
        layer["rgba"] = "00000000" + layer["rgba"][8:]
        self.assertEqual(diff(expected, actual), ["layer[0].rgba.only_transparent_rgb"])
        layer["rgba"] = "000000ff" + layer["rgba"][8:]
        self.assertEqual(diff(expected, actual), ["layer[0].rgba"])

    def test_composite_detects_opaque_replacement_and_color_error(self):
        self.assertEqual(
            composite_diff("1234560001020380", "000000ff01040380"),
            {"pixels": 2, "alpha_differences": 1, "visible_rgb_differences": 1},
        )


if __name__ == "__main__":
    unittest.main()
