"""Compare on-disk layer bounds with the original integer coordinates."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from benchmark import make_layer
from preflight import inspect


class PlacementTests(unittest.TestCase):
    def test_photoshopapi_coordinate_grid(self):
        from photoshop_adapter import write
        layers = [make_layer(str(i), origin, -origin, width, height, 255, True, i)
                  for i, (origin, width, height) in enumerate(
                      (x, w, h) for x in (-7, -3, -1, 0, 1, 3, 8, 40)
                      for w, h in ((1, 1), (2, 3), (3, 2), (5, 7), (4, 6)))]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "positions.psd"
            write(dict(width=37, height=29, layers=layers), path)
            report = inspect(path, hash_channels=True)
            self.assertEqual(len(report["layers"]), len(layers))
            for actual, source in zip(report["layers"], reversed(layers), strict=True):
                with self.subTest(layer=source["name"]):
                    for key in ("name", "left", "top", "width", "height"):
                        self.assertEqual(actual[key], source[key], key)
