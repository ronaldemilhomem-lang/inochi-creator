"""Fixtures mínimas em PSD v1 e regressões do pré-verificador."""
import hashlib
from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from preflight import Limits, inspect


def pack(code, *values):
    return struct.pack(">" + code, *values)


def section(data):
    return pack("I", len(data)) + data


def tag(key, data):
    return b"8BIM" + key + section(data) + b"\0" * (len(data) % 2)


def make_layer(name="layer", *, width=2, height=2, left=0, top=0,
               compression=0, hidden=False, blend=b"norm", kind=0,
               mask=False, bad_rle=False, duplicate=False, more_tags=b"", alpha=True):
    name_bytes = name.encode("mac_roman", errors="replace")[:255]
    pascal = bytes([len(name_bytes)]) + name_bytes
    pascal += b"\0" * (-len(pascal) % 4)
    uni = name.encode("utf-16-be")
    extra = section(pack("4iBBH", top, left, top + height, left + width, 0, 0, 0) if mask else b"")
    extra += section(b"") + pascal + tag(b"luni", pack("I", len(uni) // 2) + uni)
    if kind:
        extra += tag(b"lsct", pack("I", kind))
    extra += more_tags
    ids = [] if kind else [0, 1, 2]
    if not kind and alpha:
        ids.append(-1)
    if mask:
        ids.append(-2)
    if duplicate:
        ids.append(0)
    channels = []
    for channel in ids:
        raw = (b"\xff" if channel == -1 else b"\x40") * (width * height)
        if compression == 0:
            data = raw
        elif compression == 1:
            # Uma repetição por linha; a fixture usa larguras pequenas.
            row = bytes([257 - width, 0x40]) if width > 1 else b"\0\x40"
            if bad_rle:
                row = b"\x81\x40"
            data = pack("H" * height, *([len(row)] * height)) + row * height
        else:
            data = zlib.compress(raw)
        channels.append((channel, pack("H", compression) + data))
    records = (pack("4iH", top, left, top + height, left + width, len(channels))
               + b"".join(pack("hI", c, len(d)) for c, d in channels)
               + b"8BIM" + blend + pack("4B", 255, 0, 2 if hidden else 0, 0)
               + section(extra))
    return records, b"".join(d for _, d in channels)


def make_psd(layers, width=8, height=8, depth=8, mode=3, version=1):
    header = b"8BPS" + pack("H", version) + b"\0" * 6 + pack("HIIHH", 3, height, width, depth, mode)
    info = pack("h", len(layers)) + b"".join(r for r, _ in layers) + b"".join(d for _, d in layers)
    info += b"\0" * (len(info) % 2)
    composite = b"\0\0" + b"\x40" * (3 * width * height)
    return header + section(b"") + section(b"") + section(section(info) + section(b"")) + composite


def codes(result):
    return {i["code"] for i in result["issues"]} | {
        i["code"] for layer in result["layers"] for i in layer["issues"]}


class PreflightTests(unittest.TestCase):
    def check(self, raw, limits=Limits()):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "modelo.psd"
            path.write_bytes(raw)
            digest = hashlib.sha256(raw).hexdigest()
            result = inspect(path, limits)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            return result

    def test_odd_rle_planes_without_padding(self):
        from export_matrix import verify_channels
        # 2 compression bytes + 3 * 2 row lengths + 3 * 5 literal bytes = 23.
        record, _ = make_layer(width=4, height=3, compression=1, left=-4, hidden=True)
        for channel in range(4):
            pos = 18 + channel * 6 + 2
            record = record[:pos] + pack("I", 23) + record[pos+4:]
        def plane(value):
            return pack("4H", 1, 5, 5, 5) + (b"\x03" + bytes([value])*4)*3
        pixels = b"".join(plane(v) for v in (1, 2, 3, 255))
        doc = dict(layers=[dict(left=-4, top=0, width=4, height=3, rgba="010203ff"*12)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "odd.psd"
            path.write_bytes(make_psd([(record, pixels)]))
            self.assertEqual(verify_channels(path, doc)["odd_lengths"], 4)
            path.write_bytes(make_psd([(record, pixels[:-1] + b"\x00")]))
            with self.assertRaisesRegex(ValueError, "canal -1"):
                verify_channels(path, doc)

    def test_digest_raw_rle_and_noop(self):
        from preflight import _packbits_row
        for compression in (0, 1):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "planes.psd"
                path.write_bytes(make_psd([make_layer(compression=compression)]))
                plane = inspect(path, hash_channels=True)["layers"][0]["channels"][0]
                self.assertEqual(plane["sha256"], hashlib.sha256(b"@" * 4).hexdigest())
                self.assertNotIn("sha256", inspect(path)["layers"][0]["channels"][0])
        digest = hashlib.sha256()
        _packbits_row(bytes([128, 0, 1, 255, 2, 128]), 3, digest)
        self.assertEqual(digest.digest(), hashlib.sha256(bytes([1, 2, 2])).digest())

    def test_raw_unicode_negative_offset_and_duplicate_names(self):
        raw = make_psd([make_layer("Olho🌟", left=-3), make_layer("Olho🌟", top=-2)])
        r = self.check(raw)
        self.assertEqual(r["status"], "candidato_legado")
        self.assertEqual([l["name"] for l in r["layers"]], ["Olho🌟", "Olho🌟"])
        self.assertEqual(r["layers"][0]["left"], -3)
        self.assertEqual(r["layers"][1]["top"], -2)
        self.assertNotEqual(r["layers"][0]["index"], r["layers"][1]["index"])

    def test_independent_pillow_reads_fixture(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "document.psd"
            path.write_bytes(make_psd([make_layer(), make_layer("extra",left=1)]))
            with Image.open(path) as image:
                self.assertEqual((image.format, image.size, image.n_frames), ("PSD", (8, 8), 2))
                self.assertEqual(image.getpixel((0, 0)), (64, 64, 64))

    def test_valid_rle(self):
        self.assertEqual(self.check(make_psd([make_layer(compression=1)]))["status"],
                         "candidato_legado")

    def test_zip_and_zip_prediction_blocked(self):
        for compression in (2, 3):
            with self.subTest(compression=compression):
                report = self.check(make_psd([make_layer(compression=compression)]))
                self.assertEqual(report["status"], "incompativel_legado")
                self.assertIn("ZIP", codes(report))

    def test_zip_plain_and_predicted_masks(self):
        for compression in (2, 3):
            with self.subTest(compression=compression), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "zip.psd"
                path.write_bytes(make_psd([make_layer(mask=True, compression=compression)]))
                report = inspect(path, hash_channels=True)
                self.assertEqual(report["status"], "incompativel_legado")
                channels = report["layers"][0]["channels"]
                self.assertEqual(len(channels), 5)
                for c in channels:
                    x = 255 if c["id"] == -1 else 64
                    raw = bytes([x, x if compression == 2 else 2*x % 256])*2
                    self.assertEqual(c["sha256"], hashlib.sha256(raw).hexdigest())

    def test_zip_boundaries_and_prediction_reset(self):
        from io import BytesIO
        from preflight import Reader, _zip_plane
        width, height = 257, 520
        row = bytes(i % 256 for i in range(width))
        predicted = bytes([0]) + bytes([1]) * (width-1)
        for plain, prediction in ((predicted * height, True),
                                  (random.Random(21).randbytes(width*height), False)):
            stream = zlib.compress(plain)
            digest = hashlib.sha256()
            _zip_plane(Reader(BytesIO(stream), len(stream)), width, height, prediction, digest)
            expected = row * height if prediction else plain
            self.assertEqual(digest.digest(), hashlib.sha256(expected).digest())

    def test_zip_invalid_streams(self):
        record, data = make_layer(compression=2)
        rest = data[2 + len(zlib.compress(b"@"*4)):]
        good = zlib.compress(b"@"*4)
        cases = [good[:-1], good[:-1] + bytes([good[-1] ^ 1]), good + b"x", good + good,
                 b"", zlib.compress(b"abc"), zlib.compress(bytes(1000000))]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.psd"
            for stream in cases:
                with self.subTest(length=len(stream)):
                    changed = record[:20] + pack("I", 2 + len(stream)) + record[24:]
                    path.write_bytes(make_psd([(changed, pack("H", 2) + stream + rest)]))
                    self.assertEqual(inspect(path, hash_channels=True)["status"], "invalido")
                    self.assertEqual(inspect(path)["status"], "incompativel_legado")

    def test_zip_placement_is_separate_from_pixels(self):
        from export_matrix import zip_baseline
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shift.psd"
            path.write_bytes(make_psd([make_layer(compression=2, left=-1)]))
            layer = dict(width=2, height=2, left=0, top=0, rgba="404040ff"*4)
            doc = dict(layers=[layer])
            result = zip_baseline(path, doc)
            self.assertTrue(result["pixels_exact"])
            self.assertFalse(result["placement_exact"])
            self.assertEqual(result["offsets"], [dict(index=0, dx=-1, dy=0)])
            layer["rgba"] = "40404000"*4
            with self.assertRaisesRegex(ValueError, "canal -1"):
                zip_baseline(path, doc)

    def test_mask_raw_and_packbits(self):
        for compression in (0, 1):
            with self.subTest(compression=compression), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "mask.psd"
                path.write_bytes(make_psd([make_layer(mask=True, compression=compression)]))
                report = inspect(path, hash_channels=True)
                self.assertEqual(report["status"], "incompativel_legado")
                layer = report["layers"][0]
                plane = next(c for c in layer["channels"] if c["id"] == -2)
                self.assertEqual(plane["sha256"], hashlib.sha256(b"@" * 4).hexdigest())
                self.assertEqual(inspect(path, Limits(layer_pixels=7), hash_channels=True)["status"],
                                 "fora_escopo")

    def test_mask_offset_background_and_pixel_mismatch(self):
        from export_matrix import verify_channels
        record, data = make_layer(mask=True)
        original = pack("4iBBH", 0, 0, 2, 2, 0, 0, 0)
        changed = pack("4iBBH", 1, -1, 2, 3, 255, 0, 0)
        record = record.replace(section(original), section(changed), 1)
        mask = dict(left=-1, top=1, right=3, bottom=2, width=4, height=1,
                    defaultColor=255, rgba="404040ff"*4)
        layer = dict(left=0, top=0, width=2, height=2, rgba="404040ff"*4)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shifted.psd"
            path.write_bytes(make_psd([(record, data)]))
            def check(m):
                return verify_channels(path, dict(layers=[dict(layer, mask=m)]))
            self.assertEqual(check(mask)["mask_pixels"], 4)
            for bad in (None, dict(mask, defaultColor=0), dict(mask, left=0, right=4)):
                with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "máscara"):
                    check(bad)
            path.write_bytes(make_psd([(record, data[:-1] + b"A")]))
            with self.assertRaisesRegex(ValueError, "Pixels de máscara"):
                check(mask)

    def test_unsupported_mask_flags_are_not_approved(self):
        record, data = make_layer(mask=True)
        record = record.replace(section(pack("4iBBH", 0, 0, 2, 2, 0, 0, 0)),
                                section(pack("4iBBH", 0, 0, 2, 2, 0, 2, 0)), 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "disabled.psd"
            path.write_bytes(make_psd([(record, data)]))
            self.assertEqual(inspect(path, hash_channels=True)["status"], "fora_escopo")

    def test_mask_five_channels_blocked(self):
        report = self.check(make_psd([make_layer(mask=True)]))
        self.assertEqual(report["status"], "incompativel_legado")
        self.assertIn("MASCARA", codes(report))

    def test_hidden_nested_groups_and_unsupported_blend(self):
        layers = [make_layer("end outer", kind=3, width=0, height=0),
                  make_layer("end inner", kind=3, width=0, height=0),
                  make_layer("Boca", blend=b"hue "),
                  make_layer("Face", kind=1, width=0, height=0),
                  make_layer("Cabeça", kind=2, hidden=True, width=0, height=0)]
        r = self.check(make_psd(layers))
        self.assertEqual(r["status"], "revisar")
        boca = r["layers"][2]
        self.assertTrue(boca["visible"])
        self.assertFalse(boca["effective_visible"])
        self.assertEqual(boca["parent_indices"], [4, 3])
        self.assertTrue({"GRUPO_OCULTO", "MISTURA"} <= codes(r))

    def test_bad_rle_is_invalid(self):
        self.assertEqual(self.check(make_psd([make_layer(compression=1, bad_rle=True)]))["status"],
                         "invalido")

    def test_missing_group_end_is_invalid(self):
        raw = make_psd([make_layer("group", kind=1, width=0, height=0)])
        self.assertEqual(self.check(raw)["status"], "invalido")

    def test_duplicate_channel_is_invalid(self):
        self.assertEqual(self.check(make_psd([make_layer(duplicate=True)]))["status"],
                         "invalido")

    def test_unsupported_profile_and_limits(self):
        for kw in ({"depth": 16}, {"mode": 4}, {"version": 2}):
            self.assertEqual(self.check(make_psd([make_layer()], **kw))["status"],
                             "fora_escopo")
        raw = make_psd([make_layer(), make_layer()])
        for lim in (Limits(file_bytes=1), Limits(canvas_pixels=1),
                    Limits(layer_pixels=6), Limits(layers=1)):
            self.assertEqual(self.check(raw, lim)["status"], "fora_escopo")

    def test_special_and_unknown_tags_need_review(self):
        raw = make_psd([make_layer(more_tags=tag(b"TySh", b"") + tag(b"newX", b"abc"))])
        self.assertEqual(self.check(raw)["status"], "revisar")
        self.assertTrue({"TAG_DESCONHECIDA", "RECURSO_APARENCIA"} <= codes(self.check(raw)))

    def test_all_prefix_truncations_are_rejected(self):
        raw = make_psd([make_layer(compression=1)])
        for n in range(len(raw)):
            with self.subTest(n=n):
                self.assertNotEqual(self.check(raw[:n])["status"], "candidato_legado")

    def test_bounded_deterministic_mutations_do_not_crash(self):
        raw = make_psd([make_layer(compression=1), make_layer("Unicode🌟")])
        rng = random.Random(1703)
        for _ in range(400):
            changed = bytearray(raw)
            pos = rng.randrange(len(changed))
            changed[pos] ^= rng.randrange(1, 256)
            r = self.check(changed)
            self.assertIn(r["status"], {"candidato_legado", "revisar", "invalido",
                                        "fora_escopo", "incompativel_legado"})


if __name__ == "__main__":
    unittest.main()
