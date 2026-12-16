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
        for blend in ("multiply", "screen", "hue", "pass through"):
            with self.assertRaisesRegex(ValueError, "mistura"):
                compose((1, 1), [pixel("ff0000ff", blend=blend)])
        with self.assertRaisesRegex(ValueError, "RGBA"):
            compose((1, 1), [pixel("ffee")])
