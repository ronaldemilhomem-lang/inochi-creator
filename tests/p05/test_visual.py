# SPDX-License-Identifier: BSD-2-Clause
import copy
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p05_visual as visual
import p05_geometry as geometry


class VisualOracles(unittest.TestCase):
    def part(self):
        c = json.loads((ROOT / "tests/p05/corpus.json").read_text())["cases"][0]
        return {"mesh": {"verts": [x for v in c["vertices"] for x in v],
                         "indices": [i for f in c["faces"] for i in f]}}

    def test_spec_reuses_pinned_models_and_preserves_scope(self):
        spec = visual.load_spec()
        self.assertEqual(4, len(spec["parts"]))
        self.assertEqual({"Aka.inx", "Midori.inx"}, {p["model"] for p in spec["parts"]})
        self.assertFalse(spec["stage_complete"])

    def test_identity_and_original_mesh_preserved(self):
        part = self.part(); before = copy.deepcopy(part)
        case, frame = visual.make_case(part, "identity")
        self.assertEqual(case["vertices"], geometry.reference_pose(case, case["manual_weights"]))
        recovered = visual.physical(case["vertices"], frame)
        self.assertLess(geometry.max_error(recovered, list(zip(part["mesh"]["verts"][::2], part["mesh"]["verts"][1::2]))), 1e-12)
        self.assertEqual(before, part)

    def test_same_affine_is_analytic_independent_of_weight_generator(self):
        case, _ = visual.make_case(self.part(), "affine")
        actual = geometry.reference_pose(case, case["manual_weights"])
        angle = math.radians(12)
        expected = [[math.cos(angle)*x - math.sin(angle)*y + .35,
                     math.sin(angle)*x + math.cos(angle)*y - .25] for x, y in case["vertices"]]
        self.assertLess(geometry.max_error(actual, expected), 1e-12)

    def test_half_pose_uses_one_blend_and_same_full_targets(self):
        half, hframe = visual.make_case(self.part(), "local-half")
        full, fframe = visual.make_case(self.part(), "local-full")
        self.assertEqual(half, full)
        self.assertEqual(.5, hframe["alpha"]); self.assertEqual(1, fframe["alpha"])
        target = geometry.reference_pose(full, full["manual_weights"])
        expected = [[(a+b)/2 for a,b in zip(v,p)] for v,p in zip(full["vertices"], target)]
        self.assertLess(geometry.max_error(expected, geometry.reference_pose(dict(half, alpha=.5), half["manual_weights"])), 1e-12)

    def test_five_manual_weights_are_explicit_and_anchored(self):
        case, _ = visual.make_case(self.part(), "identity")
        self.assertEqual(5, len(set(case["handles"])))
        self.assertTrue(geometry.weights_check(case["manual_weights"], len(case["vertices"]), 5)["valid"])
        for j, i in enumerate(case["handles"]):
            self.assertEqual([float(k == j) for k in range(5)], case["manual_weights"][i])

    def test_masked_wrong_counts_or_ambiguous_part_refused(self):
        entry = {"uuid": 123, "vertices": 3, "triangles": 1}
        node = {"uuid": 123, "type": "Part", "mesh": {"verts": [0]*6, "indices": [0,1,2]}}
        self.assertIs(node, visual.find_part({"nodes": node}, entry))
        for changed in (dict(node, masks=[1]), dict(node, children=[node]), dict(node, mesh={"verts": [0]*8, "indices": [0,1,2]})):
            with self.assertRaises(ValueError): visual.find_part({"nodes": changed}, entry)

    def test_model_pointer_and_truncated_json_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "bad.inx"
            for data in (b"version https://git-lfs", b"TRNSRTS\0" + struct.pack(">I", 100) + b"{}"):
                file.write_bytes(data)
                with self.assertRaises(ValueError): visual.read_model(file)

    def test_no_network_or_binary_preparation_in_check(self):
        with patch.object(visual.models, "fetch_models", side_effect=AssertionError("network")):
            self.assertEqual(0, visual.main(["check"]))


class VisualImageControls(unittest.TestCase):
    def image(self):
        return b"".join(bytes((190, 50, 20, 255)) if 40 <= x < 216 and 40 <= y < 216 else bytes(4)
                        for y in range(256) for x in range(256))

    def test_same_pixels_and_all_negative_controls(self):
        data = self.image()
        self.assertTrue(visual.compare_rgba(data, data, 256, 256)["aprovado"])
        self.assertTrue(all(c["detected"] for c in visual.image_controls(data)))

    def test_blank_pair_cannot_pass(self):
        self.assertFalse(visual.compare_rgba(bytes(256*256*4), bytes(256*256*4), 256, 256)["aprovado"])

    def test_png_is_lossless_rgba_with_verified_crcs(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "actual.png"; data = self.image()
            visual.save_png(path, data); png = path.read_bytes()
            self.assertEqual(b"\x89PNG\r\n\x1a\n", png[:8])
            cursor = 8; compressed = b""
            while cursor < len(png):
                size, = struct.unpack_from(">I", png, cursor)
                kind, chunk = png[cursor+4:cursor+8], png[cursor+8:cursor+8+size]
                crc, = struct.unpack_from(">I", png, cursor+8+size)
                self.assertEqual(zlib.crc32(kind+chunk) & 0xffffffff, crc)
                if kind == b"IDAT": compressed += chunk
                cursor += 12+size
            rows = zlib.decompress(compressed)
            self.assertEqual(data, b"".join(rows[y*1025+1:(y+1)*1025] for y in range(256)))
            with self.assertRaises(ValueError): visual.save_png(path, b"short")


class ProvenanceControls(unittest.TestCase):
    def test_native_binary_hash_and_source_changes_cannot_be_reused(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder); binary = folder / "p05_libigl"; binary.write_bytes(b"test binary")
            source_names = ("pilotos/p05-deformacoes/driver.cpp", "pilotos/p05-deformacoes/CMakeLists.txt", "tools/p05_geometry.py")
            report = {"result": "research_executed", "failures": [],
                      "source_sha256": {p: visual.sha(ROOT/p) for p in source_names},
                      "binary_sha256": {"libigl-manual": visual.sha(binary)}}
            path = folder / "report.json"; path.write_text(json.dumps(report))
            # Windows may expand RUNNER~1 to runneradmin when resolving a Path.
            # Compare file identity rather than spelling of the same temp path.
            self.assertTrue(binary.samefile(visual.native_binary(path, binary)))
            binary.write_bytes(b"tampered")
            with self.assertRaises(ValueError): visual.native_binary(path, binary)
            report["source_sha256"][source_names[0]] = "0"*64; path.write_text(json.dumps(report))
            with self.assertRaises(ValueError): visual.native_binary(path, binary)


if __name__ == "__main__":
    unittest.main()
