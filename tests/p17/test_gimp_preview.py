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

    def test_partial_strips_nested_groups_and_clipping(self):
        from unittest.mock import patch
        from gimp_preview import _stack
        from measure_preview import scene
        layers = scene(27, 31)
        layers[0]["children"][0].update(left=-3, top=-2)
        layers[0]["children"][0]["mask"].update(left=1, top=4)
        layers[0]["children"][1].update(top=3, left=2)
        group = dict(children=layers, visible=True, opacity=197)
        expected = compose_gimp((23, 29), [group])
        with patch("gimp_preview._BAND_PIXELS", 23 * 4), patch(
                "gimp_preview._stack", wraps=_stack) as stack:
            actual = compose_gimp((23, 29), [group])
        self.assertEqual(actual.tobytes(), expected.tobytes())
        heights = [call.args[2] - call.args[1] for call in stack.call_args_list]
        self.assertEqual(set(heights), {1, 4})

    def test_offscreen_and_one_row_budget(self):
        from unittest.mock import patch
        layers = fixtures()["limites"]["layers"]
        expected = compose_gimp((31, 17), layers)
        with patch("gimp_preview._BAND_PIXELS", 1):
            actual = compose_gimp((31, 17), layers)
        self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_vertical_pattern_crosses_strip_boundaries(self):
        from unittest.mock import patch
        raw = bytes(range(4 * 5 * 11))
        layer = pixel(raw.hex(), width=5, height=11, left=-1, top=-1)
        with patch("gimp_preview._BAND_PIXELS", 6):
            image = compose_gimp((3, 9), [layer])
        self.assertEqual(image.tobytes(), b"".join(raw[i:i+12] for i in range(24, 204, 20)))
