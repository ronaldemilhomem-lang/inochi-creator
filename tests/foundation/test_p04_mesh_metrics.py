"""P04: métricas de malha e corpus de imagens (tools/p04_mesh_metrics.py, tools/p04_corpus.py)."""
from fractions import Fraction
import json
import math
from pathlib import Path
import random
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p04_corpus as corpus  # noqa: E402
import p04_mesh_metrics as mm  # noqa: E402
import q01_fixtures  # noqa: E402


def square_alpha(size=8, lo=2, hi=6):
    return bytes(255 if lo <= x < hi and lo <= y < hi else 0 for y in range(size) for x in range(size))


def reference_metrics(width, height, alpha, vertices, indices):
    """Implementação anterior, pixel a pixel (CI 47243309780): o teste exige o mesmo resultado
    da versão por intervalos de linha, que é cerca de 20 vezes mais rápida."""
    def edge_function(p, q, px, py):
        w = (q[0] - p[0]) * (py - p[1]) - (q[1] - p[1]) * (px - p[0])
        if abs(w) > 1e-6:
            return w
        p0, p1, q0, q1 = (Fraction(v) for v in (p[0], p[1], q[0], q[1]))
        return (q0 - p0) * (Fraction(py) - p1) - (q1 - p1) * (Fraction(px) - p0)

    def inside(w, p, q):
        if w != 0:
            return w > 0
        dx, dy = q[0] - p[0], q[1] - p[1]
        return dy > 0 or (dy == 0 and dx < 0)

    counts = bytearray(width * height)
    for t in range(0, len(indices) - 2, 3):
        i, j, k = indices[t:t + 3]
        a, b, c = vertices[i], vertices[j], vertices[k]
        area2 = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if len({i, j, k}) < 3 or abs(area2) < 2e-6:
            continue
        if area2 < 0:
            b, c = c, b
        x0, x1 = max(0, math.floor(min(a[0], b[0], c[0]))), min(width - 1, math.ceil(max(a[0], b[0], c[0])))
        y0, y1 = max(0, math.floor(min(a[1], b[1], c[1]))), min(height - 1, math.ceil(max(a[1], b[1], c[1])))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                px, py = x + 0.5, y + 0.5
                if inside(edge_function(a, b, px, py), a, b) and inside(edge_function(b, c, px, py), b, c) \
                        and inside(edge_function(c, a, px, py), c, a):
                    counts[y * width + x] = min(255, counts[y * width + x] + 1)
    covered = [i for i, n in enumerate(counts) if n]
    opaque = sum(1 for v in alpha if v >= mm.ALPHA_THRESHOLD)
    opaque_covered = sum(1 for i in covered if alpha[i] >= mm.ALPHA_THRESHOLD)
    return {"cobertura": round(opaque_covered / opaque, 4) if opaque else None,
            "sobra": round((len(covered) - opaque_covered) / len(covered), 4) if covered else None,
            "pixels_sobrepostos": sum(1 for n in counts if n > 1)}


class MetricsTests(unittest.TestCase):
    def test_png_roundtrip_through_the_decoder(self):
        temp = Path(tempfile.mkdtemp())
        corpus.generate(temp, only=["minusculo"])
        width, height, alpha = mm.read_png_alpha(temp / "minusculo.png")
        self.assertEqual((width, height, alpha), (8, 8, square_alpha()))

    def test_exact_cover_has_no_spill(self):
        verts = [[2, 2], [6, 2], [6, 6], [2, 6]]
        result = mm.metrics(8, 8, square_alpha(), verts, [0, 1, 2, 0, 2, 3])
        self.assertEqual((result["cobertura"], result["sobra"], result["degenerados"]), (1.0, 0.0, 0))
        self.assertEqual(result["pixels_sobrepostos"], 0, "a diagonal compartilhada conta uma vez só")
        flipped = mm.metrics(8, 8, square_alpha(), verts, [0, 2, 1, 0, 3, 2])
        self.assertEqual((flipped["cobertura"], flipped["pixels_sobrepostos"]), (1.0, 0))
        self.assertEqual(result["angulo_minimo_mediano"], 45.0)

    def test_full_quad_over_small_square_spills(self):
        verts = [[0, 0], [8, 0], [8, 8], [0, 8]]
        result = mm.metrics(8, 8, square_alpha(), verts, [0, 1, 2, 0, 2, 3])
        self.assertEqual(result["cobertura"], 1.0)
        self.assertEqual(result["sobra"], 0.75)

    def test_invalid_degenerate_duplicate_and_overlap(self):
        alpha = square_alpha()
        self.assertFalse(mm.metrics(8, 8, alpha, [[0, 0], [1, 0], [0, 1]], [0, 1, 5])["indices_validos"])
        self.assertFalse(mm.metrics(8, 8, alpha, [[0, 0], [1, 0], [0, 1]], [0, 1])["indices_validos"])
        flat = mm.metrics(8, 8, alpha, [[0, 0], [4, 4], [8, 8]], [0, 1, 2])
        self.assertEqual(flat["degenerados"], 1)
        twice = mm.metrics(8, 8, alpha, [[2, 2], [6, 2], [6, 6], [2, 2]], [0, 1, 2, 3, 1, 2])
        self.assertEqual(twice["vertices_duplicados"], 1)
        self.assertGreater(twice["pixels_sobrepostos"], 0)
        outside = mm.metrics(8, 8, alpha, [[-5, 0], [1, 0], [0, 1]], [0, 1, 2])
        self.assertEqual(outside["vertices_fora_da_imagem"], 1)

    def test_center_next_to_a_shared_edge_counts_once(self):
        # Malha do cdt-interno na "grande": o centro (242,5; 748,5) fica a 5,7e-14 da aresta
        # compartilhada; em ponto flutuante um triângulo dava 0,0 e o pixel contava duas vezes.
        verts = [[228.5, 724.1], [260.25, 723.65], [240, 752], [272, 752]]
        alpha = bytes(255 for _ in range(300 * 760))
        result = mm.metrics(300, 760, alpha, verts, [0, 1, 2, 3, 2, 1])
        self.assertEqual(result["pixels_sobrepostos"], 0)

    def test_row_spans_match_the_pixel_by_pixel_reference(self):
        rng = random.Random(20261203)
        alpha = bytes(rng.choice((0, 14, 15, 255)) for _ in range(40 * 30))
        grids = (lambda: rng.randint(-4, 88) / 2, lambda: rng.uniform(-3, 45), lambda: rng.randint(-2, 44) + 0.5)
        for case in range(60):
            pick = grids[case % 3]
            verts = [[pick(), pick()] for _ in range(12)]
            verts += [[20.5, 15.5], [10.5, 15.5], [20.5, 5.5], [30.5, 25.5]]  # vértices sobre centros de pixel
            tris = [rng.randrange(len(verts)) for _ in range(3 * 14)] + [12, 13, 14, 12, 14, 15, 12, 15, 13]
            with self.subTest(case):
                fast = mm.metrics(40, 30, alpha, verts, tris)
                self.assertEqual({k: fast[k] for k in ("cobertura", "sobra", "pixels_sobrepostos")},
                                 reference_metrics(40, 30, alpha, verts, tris))

    def test_row_limit_is_exact_when_the_float_floor_is_wrong(self):
        # X - 0,5 = 559,99999999999994 exatos; em ponto flutuante dá 560,0 e o piso erra.
        p, q = (168.15, 73.45), (47.75, 56.25)
        self.assertEqual(mm.edge_limit(p, q, 129.5), ("desde", 560))
        self.assertEqual(mm.edge_limit(q, p, 129.5), ("ate", 559))

    def test_interior_vertices_and_longest_edge(self):
        verts = [[0, 0], [8, 0], [8, 8], [0, 8], [4, 4]]
        fan = [0, 1, 4, 1, 2, 4, 2, 3, 4, 3, 0, 4]
        result = mm.metrics(8, 8, square_alpha(), verts, fan)
        self.assertEqual((result["vertices_internos"], result["aresta_maxima"]), (1, 8.0))
        quad = mm.metrics(8, 8, square_alpha(), verts[:4], [0, 1, 2, 0, 2, 3])
        self.assertEqual((quad["vertices_internos"], quad["aresta_maxima"]), (0, 11.31))

    def test_corpus_manifest_covers_every_case(self):
        manifest = json.loads((ROOT / "tests/fixtures/p04/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(manifest["files"]), sorted(f"{n}.png" for n in corpus.CASES))
        temp = Path(tempfile.mkdtemp())
        small = corpus.generate(temp, only=["anel", "minusculo"])
        for name, info in small.items():
            self.assertEqual(info["sha256_pixels"], manifest["files"][name]["sha256_pixels"], name)


class ModelTexturesTests(unittest.TestCase):
    def test_albedo_of_each_part_becomes_one_png_with_the_same_alpha(self):
        temp = Path(tempfile.mkdtemp())
        data, _info = q01_fixtures.corpus()["chibi-30.inx"]
        (temp / "chibi-30.inx").write_bytes(data)
        files = corpus.write_models([temp / "chibi-30.inx"], temp / "out")
        model, textures = q01_fixtures.unpack_model(data)
        self.assertEqual(len(files), len(q01_fixtures.parts(model)))
        first = files["chibi-30-000.png"]
        self.assertEqual(first["nos"], ["000_Cabeça"])
        width, height, alpha = mm.read_png_alpha(temp / "out" / "chibi-30-000.png")
        self.assertEqual((width, height), (first["largura"], first["altura"]))
        tga = textures[0]  # BGRA sem compressão, origem em cima
        self.assertEqual(alpha, tga[18:][3::4])
        self.assertEqual(first["pixels_opacos"], sum(1 for a in alpha if a >= mm.ALPHA_THRESHOLD))

    def test_png_writer_keeps_the_previous_bytes(self):
        # Mesmos bytes da versão pixel a pixel: o manifesto do corpus e os PNGs não mudam.
        rows = [bytes([0, 15, 255]), bytes([7, 8, 9])]
        raw = b"".join(b"\0" + b"".join(bytes(corpus.COLOR) + bytes([a]) for a in row) for row in rows)
        self.assertIn(__import__("zlib").compress(raw, 9), corpus.png(3, 2, rows))


if __name__ == "__main__":
    unittest.main()
