import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from benchmark import fixtures
from preview import compose


def pixel(rgba, **extra):
    return dict(width=1, height=1, left=0, top=0, visible=True, opacity=255, rgba=rgba, **extra)


class PreviewTests(unittest.TestCase):
    def test_flat_reference(self):
        for doc in fixtures().values():
            image = compose((doc["width"], doc["height"]), doc["layers"])
            self.assertEqual(image.tobytes().hex(), doc["composite"])

    def test_group_opacity_after_composition(self):
        group = dict(visible=True, opacity=128, children=[pixel("ff0000ff"), pixel("0000ffff")])
        self.assertEqual(compose((1, 1), [group]).getpixel((0, 0)), (255, 0, 0, 128))
        self.assertEqual(compose((1, 1), [group], bottom_first=True).getpixel((0, 0)), (0, 0, 255, 128))
        group["visible"] = False
        self.assertEqual(compose((1, 1), [group]).getpixel((0, 0)), (0, 0, 0, 0))

    def test_mask_in_document_coordinates(self):
        mask = pixel("808080ff", defaultColor=0)
        layer = pixel("0000ffff" * 3, mask=mask)
        layer.update(width=3, left=-1)
        self.assertEqual(list(compose((2, 1), [layer]).getchannel("A").tobytes()), [128, 0])
        mask["defaultColor"] = 255
        self.assertEqual(compose((2, 1), [layer]).getpixel((1, 0)), (0, 0, 255, 255))

    def test_explicit_refusal(self):
        for blend in ("overlay", "pass through"):
            with self.assertRaisesRegex(ValueError, "mistura"):
                compose((1, 1), [pixel("ff0000ff", blend=blend)])
        with self.assertRaisesRegex(ValueError, "RGBA"):
            compose((1, 1), [pixel("ffee")])

    def test_opaque_vectors(self):
        for mode, bg, fg, expected in (
            ("multiply", "4080ffff", "808040ff", (32, 64, 64)),
            ("screen", "4080ffff", "808040ff", (160, 192, 255)),
            ("hue", "00ff00ff", "ff0000ff", (255, 106, 106)),
            ("hue", "0000ffff", "ff0000ff", (94, 0, 0)),
            ("hue", "00ff00ff", "808080ff", (150, 150, 150)),
            ("hue", "606060ff", "ff0000ff", (96, 96, 96)),
        ):
            with self.subTest(mode=mode, bg=bg, fg=fg):
                im = compose((1, 1), [pixel(fg, blend=mode), pixel(bg)])
                self.assertEqual(im.getpixel((0, 0)), (*expected, 255))

    def test_translucent_source_over(self):
        # Red over blue, both 128/255. The overlap is black or magenta.
        for mode, expected in (("multiply", (85, 0, 85, 192)), ("screen", (170, 0, 170, 192))):
            im = compose((1, 1), [pixel("ff000080", blend=mode), pixel("0000ff80")])
            self.assertEqual(im.getpixel((0, 0)), expected)

    def test_zero_alpha_and_clipping_across_strips(self):
        for mode in ("multiply", "screen", "hue"):
            top = pixel("ff000080" * 132, blend=mode)
            top.update(width=2, height=66, left=-1, top=-1)
            im = compose((2, 65), [top, pixel("0000ff00")])
            self.assertEqual(im.getpixel((0, 64)), (255, 0, 0, 128))
            self.assertEqual(im.getpixel((1, 64)), (0, 0, 0, 0))
            im = compose((1, 1), [pixel("12345600", blend=mode), pixel("acbdce80")])
            self.assertEqual(im.getpixel((0, 0)), (172, 189, 206, 128))
