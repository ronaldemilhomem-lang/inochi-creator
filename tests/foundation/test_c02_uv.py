"""C02 (rascunho): escolha do remapeamento de UV e lista de lacunas."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import c02_uv as m  # noqa: E402


def ret(w, h, x0, y0, x1, y1):
    return [[255 if x0 <= x < x1 and y0 <= y < y1 else 0 for x in range(w)] for y in range(h)]


class Remapear(unittest.TestCase):
    def test_mesmo_desenho_em_dobro_estica(self):
        r = m.remapear(ret(40, 40, 10, 10, 30, 30), ret(80, 80, 20, 20, 60, 60))
        self.assertEqual(r["metodo"], "esticar")
        self.assertEqual(r["classe"], "compativel")

    def test_tela_cresceu_dos_dois_lados_pixel_centro(self):
        # mesmo desenho 20x20, tela 40 -> 60, centralizado
        r = m.remapear(ret(40, 40, 10, 10, 30, 30), ret(60, 60, 20, 20, 40, 40))
        self.assertEqual(r["metodo"], "pixel_centro")
        self.assertEqual(r["iou"]["pixel_centro"], 1.0)

    def test_tela_cresceu_de_um_lado_alinha_caixa(self):
        # desenho igual, mas a tela ganhou 20 px só à direita e embaixo
        r = m.remapear(ret(40, 40, 10, 10, 30, 30), ret(60, 60, 10, 10, 30, 30))
        self.assertEqual(r["metodo"], "alinhar_caixa")
        self.assertEqual(r["classe"], "compativel")
        self.assertLess(r["iou"]["pixel_centro"], 0.9)

    def test_uv_segue_o_desenho(self):
        uvs = [[0.25, 0.25], [0.7, 0.7]]  # dentro do desenho na imagem velha
        r = m.remapear(ret(40, 40, 10, 10, 30, 30), ret(60, 60, 10, 10, 30, 30), uvs)
        for got, want in zip(sum(r["uvs"], []), [10 / 60, 10 / 60, 28 / 60, 28 / 60]):
            self.assertAlmostEqual(got, want, places=5)
        self.assertEqual(r["avisos"], [])

    def test_faixa_nao_serve_so_por_alinhar_caixa(self):
        # quadrado cheio -> faixa de 1 px: as caixas alinham, mas a distorção reprova
        r = m.remapear(ret(40, 40, 0, 0, 40, 40), ret(40, 40, 0, 0, 40, 1))
        self.assertEqual(r["iou"]["alinhar_caixa"], 1.0)
        self.assertEqual(r["classe"], "incompativel")

    def test_proporcao_trocada_incompativel(self):
        r = m.remapear(ret(40, 40, 10, 10, 30, 30), ret(80, 40, 20, 10, 60, 30))
        self.assertEqual(r["classe"], "incompativel")

    def test_distorce_pouco_avisa_e_fica_em_risco(self):
        # tela cresceu de um lado e o desenho ficou 10% mais largo
        r = m.remapear(ret(40, 40, 10, 10, 30, 30), ret(60, 60, 10, 10, 32, 30))
        self.assertEqual(r["metodo"], "alinhar_caixa")
        self.assertEqual(r["classe"], "risco")
        self.assertTrue(any("distorce" in a for a in r["avisos"]))

    def test_uv_fora_e_transparente_avisam(self):
        uvs = [[0.0, 0.0], [0.99, 0.99], [0.5, 0.5]]
        r = m.remapear(ret(40, 40, 0, 0, 40, 40), ret(40, 40, 0, 0, 40, 40), uvs)
        self.assertEqual(r["avisos"], [])
        # pixel_centro com tela 40 -> 60: UVs (0,0) e (1,1) vão para dentro; a borda nova é transparente
        r = m.remapear(ret(40, 40, 0, 0, 40, 40), ret(60, 60, 10, 10, 50, 50), [[0.0, 0.0], [0.5, 0.5]])
        self.assertEqual(r["metodo"], "pixel_centro")
        self.assertEqual(r["avisos"], [])
        # a mesma UV com transformação que joga para fora da imagem
        r = m.remapear(ret(40, 40, 0, 0, 40, 40), ret(20, 20, 0, 0, 20, 20), [[-0.2, 0.5], [0.5, 0.5]])
        self.assertTrue(any("fora da imagem" in a for a in r["avisos"]))


class Lacunas(unittest.TestCase):
    def test_real_ok(self):
        self.assertEqual(m.conferir(json.loads(m.DOC.read_text(encoding="utf-8"))), [])

    def test_trecho_que_sumiu_reprova(self):
        d = json.loads(m.DOC.read_text(encoding="utf-8"))
        d["lacunas"][0]["trecho"] = "newData.uvs ~= transformarUV(vertex.position);"
        self.assertTrue(any("não está mais" in e for e in m.conferir(d)))

    def test_main_check(self):
        self.assertEqual(m.main(["check"]), 0)


if __name__ == "__main__":
    unittest.main()
