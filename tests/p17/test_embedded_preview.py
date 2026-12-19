"""Independent regression checks on the staged native RGB8 output."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from embedded_preview import publish
from test_preflight import make_layer, make_psd


class EmbeddedPreviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name) / "original.psd"
        self.target.write_bytes(b"original")
        self.native = make_psd([make_layer(width=2, height=1)], width=2, height=1)
        self.source = dict(width=2, height=1, layers=[
            dict(left=0, top=0, width=2, height=1, visible=True, opacity=255,
                 rgba="404040ff404040ff")])

    def write(self, path):
        path.write_bytes(self.native)

    def test_opaque_and_original_layers(self):
        publish(self.source, self.target, self.write)
        result = self.target.read_bytes()
        # The fixture has two empty sections, then the layer block and RAW RGB.
        self.assertEqual(result[14:42], self.native[14:42])
        self.assertEqual(result[44:-10], self.native[44:-8])
        with Image.open(self.target) as image:
            self.assertEqual(image.tobytes(), bytes.fromhex("404040ff404040ff"))

    def test_white_matte_and_hidden_layer(self):
        self.source["layers"][0].update(opacity=128, rgba="ff0000ff00ff0000")
        publish(self.source, self.target, self.write)
        with Image.open(self.target) as image:
            self.assertEqual(image.tobytes(), bytes.fromhex("ff7f7f80ffffff00"))
        self.source["layers"][0]["visible"] = False
        publish(self.source, self.target, self.write)
        with Image.open(self.target) as image:
            self.assertEqual(image.getchannel("A").tobytes(), bytes(2))

    def test_invalid_native_preserves_destination(self):
        self.native = self.native[:-4]
        with self.assertRaises(ValueError):
            publish(self.source, self.target, self.write)
        self.assertEqual(self.target.read_bytes(), b"original")

    def test_failed_verification_preserves_destination(self):
        with patch("embedded_preview.Image.open", side_effect=OSError("read failed")):
            with self.assertRaises(OSError):
                publish(self.source, self.target, self.write)
        self.assertEqual(self.target.read_bytes(), b"original")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
