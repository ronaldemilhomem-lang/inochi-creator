import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from benchmark import fixtures
from gimp_preview import compose_gimp
from preview import compose


def pixel(color, **overrides):
    return dict(dict(width=1, height=1, left=0, top=0, visible=True, opacity=255,
                     rgba=color), **overrides)


class GimpPreviewTests(unittest.TestCase):
    def test_lch_hue_keeps_standard_separate(self):
        layers = [pixel("ff0000ff", blend="hue"), pixel("00ff00ff")]
        original = copy.deepcopy(layers)
        self.assertEqual(compose_gimp((1, 1), layers).getpixel((0, 0)), (255, 133, 83, 255))
        self.assertEqual(compose((1, 1), layers).getpixel((0, 0)), (255, 106, 106, 255))
        self.assertEqual(layers, original)

    def test_achromatic_foreground(self):
        layers = [pixel("808080ff", blend="hue"), pixel("123456ff")]
        self.assertEqual(compose_gimp((1, 1), layers).tobytes().hex(), "123456ff")

    def test_alpha_final_rounding_and_reversed_stack(self):
        layers = fixtures()["camadas"]["layers"]
        a = compose_gimp((37, 29), layers)
        b = compose_gimp((37, 29), list(reversed(layers)), bottom_first=True)
        self.assertEqual(a.tobytes(), b.tobytes())
        self.assertEqual(a.getpixel((6, 4))[3], 198)
        self.assertEqual(a.getpixel((7, 8))[3], 192)

    def test_hidden_parent_and_offset_mask(self):
        mask = pixel("404040ff", defaultColor=255, left=1)
        base = pixel("ff0000ffff0000ff", width=2, mask=mask)
        group = dict(children=[pixel("00ff00ff")], visible=False, opacity=255)
        image = compose_gimp((2, 1), [group, base])
        self.assertEqual(image.getchannel("A").tobytes(), bytes([255, 64]))

    def test_unknown_mode_fails(self):
        with self.assertRaises(ValueError):
            compose_gimp((1, 1), [pixel("010203ff", blend="other")])
