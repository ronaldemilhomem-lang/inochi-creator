import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from export_verified import appearance_metrics, validate_manifest, verified_export


def manifest():
    return dict(width=2,height=1,layers=[dict(name="olho🎭",visible=True,opacity=255,
        blend="normal",left=0,top=0,width=2,height=1,rgba="ff0000ff3060c080")])


def fake_adapter(command,source,dest):
    if command=="write":
        # Stub only for publication failure behavior; real PSD in matrix.
        dest.write_bytes(source.read_bytes())
    else:
        dest.write_bytes(source.read_bytes())


class ExportVerifiedTests(unittest.TestCase):
    def test_matte_quantization_is_not_visible_loss(self):
        # Low alpha may lose a large straight RGB amount, but stays within one level.
        e=bytes.fromhex("ff803001")
        o=bytes.fromhex("ff000001")
        m=appearance_metrics(e,o)
        self.assertTrue(m["passed"])
        self.assertGreater(m["raw_rgb_max_delta"],100)

    def test_reject_alpha_opaque_and_visible_color_loss(self):
        for e,o in [("ff000080","ff0000ff"),("ff0000ff","fe0000ff"),("ff000080","00000080")]:
            with self.subTest(e=e,o=o):
                self.assertFalse(appearance_metrics(bytes.fromhex(e),bytes.fromhex(o))["passed"])

    def test_fully_transparent_rgb_is_not_visible(self):
        self.assertTrue(appearance_metrics(bytes.fromhex("12345600"),bytes.fromhex("ffffff00"))["passed"])

    def test_manifest_rejects_unsupported_and_bad_values(self):
        for field,value in [("blend","pass through"),("opacity",True),("left",2**31),("rgba","zz"*8),
                            ("clipping",True),("width",0),("visible",1)]:
            doc=manifest()
            doc["layers"][0][field]=value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_manifest(doc)

    def test_verified_publication_and_no_clobber(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"modelo.psd"
            r=verified_export(manifest(),p,invoke=fake_adapter,inspect_psd=lambda _:{"status":"candidato_legado"})
            self.assertTrue(r["appearance"]["passed"])
            before=p.read_bytes()
            with self.assertRaises(FileExistsError):
                verified_export(manifest(),p,invoke=fake_adapter)
            self.assertEqual(before,p.read_bytes())
            self.assertEqual(list(Path(root).iterdir()),[p])

    def test_invalid_composite_or_layer_preserves_original(self):
        for kind in ("layer","composite","process","preflight"):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as root:
                p=Path(root)/"modelo.psd"
                p.write_bytes(b"original")
                def broken(cmd,src,dst):
                    if cmd=="read":
                        if kind=="process":
                            raise RuntimeError("reader failed")
                        got=json.loads(src.read_text())
                        if kind=="layer":
                            got["layers"][0]["name"]="wrong"
                        elif kind=="composite":
                            got["composite"]="000000ff"*2
                        dst.write_text(json.dumps(got))
                    else:
                        fake_adapter(cmd,src,dst)
                with self.assertRaises((ValueError,RuntimeError)):
                    verified_export(manifest(),p,replace=True,invoke=broken,
                                    inspect_psd=lambda _:{"status":"invalido" if kind=="preflight" else "candidato_legado"})
                self.assertEqual(p.read_bytes(),b"original")
                self.assertEqual(list(Path(root).iterdir()),[p])

    def test_explicit_replace(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"modelo.psd"
            p.write_bytes(b"original")
            verified_export(manifest(),p,replace=True,invoke=fake_adapter,
                            inspect_psd=lambda _:{"status":"candidato_legado"})
            self.assertNotEqual(p.read_bytes(),b"original")


if __name__=="__main__":
    unittest.main()
