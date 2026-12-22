import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p18"))
from validate_project import validate


class ProjectExportTests(unittest.TestCase):
    def test_invalid_sequence(self):
        with self.assertRaises(ValueError):
            validate([])
        with tempfile.TemporaryDirectory() as directory:
            a, b = Path(directory) / "a.png", Path(directory) / "b.png"
            Image.new("RGBA", (32, 32)).save(a)
            for size in [(32, 30), (31, 32)]:
                with self.subTest(size=size), self.assertRaises(ValueError):
                    Image.new("RGBA", size).save(b)
                    validate([a, b] if size[0] == 32 else [b, b])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "requer leitores FFmpeg e FFprobe")
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = []
            for i in range(4):
                frame = Image.new("RGBA", (64, 64))
                x = i * 12
                frame.paste((240, 90, 30, 255), (x, 16, x + 24, 48))
                path = Path(directory) / f"sample {i}.png"
                frame.save(path)
                paths.append(path)
            result = validate(paths, os.getenv("P18_FFMPEG") or "ffmpeg")
            self.assertEqual(result["visible_pixels"], 4 * 24 * 32)
            self.assertTrue(result["gif_alpha_matches"])
            self.assertEqual(result["gif_visible_rgb_mae"], 0)
            self.assertLess(result["mp4_rgb_mae"], 10)
            self.assertCountEqual(Path(directory).iterdir(), paths)
