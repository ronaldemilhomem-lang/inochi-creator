"""C01 (rascunho): classificação da troca de textura e lista de lacunas."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import c01_texturas as m  # noqa: E402


def retangulo(w, h, x0, y0, x1, y1):
    """Imagem w x h transparente com um retângulo opaco [x0,x1) x [y0,y1)."""
    return [[255 if x0 <= x < x1 and y0 <= y < y1 else 0 for x in range(w)] for y in range(h)]


def doc():
    return json.loads(m.DOC.read_text(encoding="utf-8"))


class Classificar(unittest.TestCase):
    def test_mesma_imagem_compativel(self):
        a = retangulo(40, 40, 10, 10, 30, 30)
        r = m.comparar(a, a, [[15, 15], [25, 25]])
        self.assertEqual(r["classe"], "compativel")
        self.assertFalse(r["precisa_remapear_uv"])

    def test_dobro_do_tamanho_compativel_mas_remapeia(self):
        r = m.comparar(retangulo(40, 40, 10, 10, 30, 30), retangulo(80, 80, 20, 20, 60, 60))
        self.assertEqual(r["classe"], "compativel")
        self.assertTrue(r["precisa_remapear_uv"])

    def test_contorno_pouco_diferente_risco(self):
        # 20x20 contra 20x22: IoU 400/440, diferença ~9%
        r = m.comparar(retangulo(40, 40, 10, 10, 30, 30), retangulo(40, 40, 10, 10, 30, 32))
        self.assertEqual(r["classe"], "risco")

    def test_desenho_outro_incompativel(self):
        r = m.comparar(retangulo(40, 40, 0, 0, 20, 40), retangulo(40, 40, 20, 0, 40, 40))
        self.assertEqual(r["classe"], "incompativel")

    def test_proporcao_diferente_incompativel(self):
        r = m.comparar(retangulo(40, 40, 0, 0, 40, 40), retangulo(80, 40, 0, 0, 80, 40))
        self.assertGreater(r["medidas"]["proporcao"], 0.2)
        self.assertEqual(r["classe"], "incompativel")

    def test_vertices_no_transparente_pesam(self):
        a = retangulo(40, 40, 0, 0, 40, 40)
        b = retangulo(40, 40, 0, 0, 40, 39)  # contorno quase igual (2,5%)
        verts = [[x, 39] for x in range(0, 40, 4)] + [[20, 20]] * 10  # metade na linha que sumiu
        r = m.comparar(a, b, verts)
        self.assertEqual(r["medidas"]["vertices_fora"], 0.5)
        self.assertEqual(r["classe"], "incompativel")

    def test_nova_toda_transparente(self):
        r = m.comparar(retangulo(10, 10, 0, 0, 10, 10), retangulo(10, 10, 0, 0, 0, 0))
        self.assertEqual(r["classe"], "incompativel")


class Lacunas(unittest.TestCase):
    def test_real_ok(self):
        self.assertEqual(m.conferir(doc()), [])

    def test_trecho_que_sumiu_reprova(self):
        d = doc(); d["lacunas"][1]["trecho"] = "foreach(i; 1..TextureUsage.COUNT) {"
        self.assertTrue(any("não está mais" in e for e in m.conferir(d)))

    def test_limites_invertidos_reprovam(self):
        d = doc(); d["heuristica"]["compativel_ate"] = 0.3
        self.assertTrue(any("heuristica" in e for e in m.conferir(d)))

    def test_main_check(self):
        self.assertEqual(m.main(["check"]), 0)


if __name__ == "__main__":
    unittest.main()
