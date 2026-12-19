import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess

from compat import bake, convert, verified_export


def sample():
    layer = dict(name="Óleo", visible=True, opacity=210, blend="normal",
                 left=-1, top=1, width=3, height=1, rgba="12345680"*3,
                 mask=dict(left=-2, top=1, right=1, bottom=2, width=3, height=1,
                           defaultColor=0, rgba="000000ff808080ffffffffff"))
    return dict(width=4, height=3, layers=[layer])


class Masks(unittest.TestCase):
    def test_partial(self):
        layer = sample()["layers"][0]
        result = bake(layer)
        self.assertEqual(result["rgba"], "123456401234568012345600")
        self.assertEqual(result["opacity"], 210)
        self.assertNotIn("mask", result)
        self.assertIn("mask", layer)

    def test_outside(self):
        layer = sample()["layers"][0]
        layer["mask"].update(top=-10, bottom=-9, defaultColor=255)
        self.assertEqual(bake(layer)["rgba"], layer["rgba"])

    def test_invalid_and_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp)/"input.psd", Path(tmp)/"copy.psd"
            src.write_bytes(b"8BPS")
            with patch("compat.adapter") as adapter:
                with self.assertRaises(ValueError):
                    convert(src, dst, Path("reader.exe"))
                self.assertFalse(dst.exists())
                dst.write_bytes(b"existing")
                with self.assertRaises(FileExistsError):
                    convert(src, dst, Path("reader.exe"))
                self.assertEqual(dst.read_bytes(), b"existing")
                adapter.assert_not_called()

    @unittest.skipUnless(Path("reader.exe").exists(), "requer leitor nativo da CI")
    def test_native(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp)/"input.psd", Path(tmp)/"copy.psd"
            verified_export(sample(), src)
            initial = src.read_bytes()
            original = subprocess.run
            with patch("compat.subprocess.run") as run:
                def mismatch(args, **kwargs):
                    if args[0].endswith("reader.exe"):
                        return subprocess.CompletedProcess(args, 0, b"{}")
                    return original(args, **kwargs)
                run.side_effect = mismatch
                with self.assertRaisesRegex(ValueError, "psd-d divergente"):
                    convert(src, dst, Path("reader.exe"))
                self.assertFalse(dst.exists())
            self.assertTrue(convert(src, dst, Path("reader.exe"))["native_exact"])
            self.assertEqual(initial, src.read_bytes())
            with self.assertRaises(ValueError):
                convert(dst, Path(tmp)/"second.psd", Path("reader.exe"))


if __name__ == "__main__":
    unittest.main()
