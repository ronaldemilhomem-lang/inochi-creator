"""INP/INX container inspection and bounds checking (Q01)."""
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import inx_inspect as ii


def png(width, height):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", width, height) + b"\x08\x06\x00\x00\x00"


def build(puppet, textures=(), extensions=None):
    body = json.dumps(puppet).encode()
    data = ii.MAGIC + struct.pack(">I", len(body)) + body + ii.TEX_SECTION + struct.pack(">I", len(textures))
    for encoding, blob in textures:
        data += struct.pack(">I", len(blob)) + bytes([encoding]) + blob
    if extensions is not None:
        data += ii.EXT_SECTION + struct.pack(">I", len(extensions))
        for name, payload in extensions:
            data += struct.pack(">I", len(name)) + name.encode() + struct.pack(">I", len(payload)) + payload
    return data


PUPPET = {
    "meta": {"name": "Fixture", "version": "1.0-alpha", "artist": "Teste"},
    "physics": {"pixelsPerMeter": 1000, "gravity": 9.8},
    "nodes": {"type": "Node", "name": "Root", "children": [
        {"type": "Part", "name": "A", "mesh": {"verts": [0, 0, 1, 0, 0, 1], "indices": [0, 1, 2]}, "masks": [{"source": 2}]},
        {"type": "Composite", "name": "G", "children": [
            {"type": "Part", "name": "B", "mesh": {"verts": [0, 0, 1, 0, 1, 1, 0, 1], "indices": [0, 1, 2, 0, 2, 3]}},
            {"type": "SimplePhysics", "name": "P"}]}]},
    "param": [{"name": "Head", "is_vec2": True, "bindings": [{}, {}]}, {"name": "Eye", "is_vec2": False, "bindings": [{}]}],
    "automation": [], "animations": {"idle": {}},
}


class InspectTests(unittest.TestCase):
    def test_counts_nodes_meshes_parameters_and_textures(self):
        data = build(PUPPET, [(0, png(2048, 1024)), (0, b"")], [("com.inochi2d.inochi-creator.x", b"{}")])
        report = ii.inspect(data)
        self.assertEqual(report["node_types"], {"Composite": 1, "Node": 1, "Part": 2, "SimplePhysics": 1})
        self.assertEqual((report["drawables"], report["masked_drawables"], report["max_depth"]), (2, 1, 2))
        self.assertEqual((report["vertices"], report["triangles"]), (7, 3))
        self.assertEqual((report["parameters"], report["parameters_2d"], report["bindings"]), (2, 1, 3))
        self.assertEqual((report["texture_max_width"], report["texture_max_height"]), (2048, 1024))
        self.assertEqual(report["extensions"], [{"name": "com.inochi2d.inochi-creator.x", "bytes": 2}])
        self.assertEqual((report["trailing_bytes"], report["animations"]), (0, 1))

    def test_every_truncation_is_reported_as_inx_error(self):
        data = build(PUPPET, [(0, png(4, 4))], [("ext", b"[1]")])
        for cut in range(len(data)):
            truncated = data[:cut]
            try:
                ii.inspect(truncated)
            except ii.InxError:
                continue
            # Cutting exactly before the optional EXT_SECT yields a valid file without extensions.
            self.assertGreaterEqual(cut, len(build(PUPPET, [(0, png(4, 4))])), f"corte {cut} aceito")

    def test_wrong_magic_bad_json_and_oversized_length(self):
        valid = build(PUPPET)
        cases = [b"XXXXXXXX" + valid[8:], valid[:12] + b"!" + valid[13:],
                 valid[:8] + struct.pack(">I", 10 ** 9) + valid[12:]]
        for case in cases:
            with self.assertRaises(ii.InxError):
                ii.inspect(case)

    def test_tga_size_and_nul_padded_metadata(self):
        tga = bytes([0, 0, 2]) + bytes(9) + struct.pack("<HH", 512, 256) + bytes([32, 8]) + bytes(16)
        puppet = json.loads(json.dumps(PUPPET))
        puppet["meta"]["artist"] = "Teste\u0000\u0000"
        report = ii.inspect(build(puppet, [(1, tga)]))
        self.assertEqual((report["texture_max_width"], report["texture_max_height"]), (512, 256))
        self.assertEqual(report["meta"]["artist"], "Teste")
        self.assertEqual(report["meta_nul_padded_fields"], ["artist"])

    def test_malformed_mesh_is_flagged(self):
        broken = json.loads(json.dumps(PUPPET))
        broken["nodes"]["children"][0]["mesh"]["indices"] = [0, 1]
        self.assertEqual(ii.inspect(build(broken))["malformed_meshes"], ["A"])


if __name__ == "__main__":
    unittest.main()


class MutantTests(unittest.TestCase):
    def test_all_mutants_are_rejected_and_deterministic(self):
        import inx_mutants
        source = build(PUPPET, [(0, png(64, 64) + b"\0" * 64)], [("com.example", b'{"a":1}')])
        first = inx_mutants.mutants(source)
        self.assertEqual([m[0] for m in first], [m[0] for m in inx_mutants.mutants(source)])
        self.assertGreaterEqual(len(first), 10)
        for name, _, blob in first:
            with self.assertRaises(ii.InxError, msg=name):
                ii.inspect(blob)

    def test_invalid_source_is_refused(self):
        import inx_mutants
        with self.assertRaises(ii.InxError):
            inx_mutants.mutants(b"not an inx")
