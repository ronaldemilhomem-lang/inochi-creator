"""P04: métricas de malha e corpus de imagens (tools/p04_mesh_metrics.py, tools/p04_corpus.py)."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p04_corpus as corpus  # noqa: E402
import p04_mesh_metrics as mm  # noqa: E402


def square_alpha(size=8, lo=2, hi=6):
    return bytes(255 if lo <= x < hi and lo <= y < hi else 0 for y in range(size) for x in range(size))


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


if __name__ == "__main__":
    unittest.main()
