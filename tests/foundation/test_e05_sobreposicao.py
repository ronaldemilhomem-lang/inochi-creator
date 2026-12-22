"""E05 (rascunho): alinhamento por pontos, ponto errado listado, ajuste manual, opacidade e projeção."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import e02_manequins as e2  # noqa: E402
import e05_sobreposicao as m  # noqa: E402

ADULTA = e2.PREDEFINICOES["adulto-feminino"]


class Alinhar(unittest.TestCase):
    def test_sem_ruido_e_exato(self):
        o, _ = m.marcos_2d(ADULTA, (20, 5, 0))
        certo = m.Ajuste(escala=1.3, rotacao=12, dx=40, dy=-25)
        d = {n: certo.aplicar(p) for n, p in o.items()}
        aj, rel = m.alinhar(o, d)
        self.assertAlmostEqual(aj.escala, 1.3, places=9)
        self.assertAlmostEqual(aj.rotacao, 12, places=7)
        self.assertLess(rel["erro_max_px"], 1e-6)
        self.assertEqual(rel["fora"], [])

    def test_dois_pontos_bastam_um_nao(self):
        o = {"olho_e": (10.0, 0.0), "olho_d": (-10.0, 0.0)}
        d = {"olho_e": (120.0, 50.0), "olho_d": (80.0, 50.0)}
        aj, _ = m.alinhar(o, d)
        self.assertAlmostEqual(aj.escala, 2.0)
        with self.assertRaisesRegex(ValueError, "2 pontos"):
            m.alinhar({"nariz": (0, 0)}, {"nariz": (1, 1)})
        with self.assertRaisesRegex(ValueError, "mesmo lugar"):
            m.alinhar({"a": (1, 1), "b": (1, 1)}, {"a": (0, 0), "b": (5, 5)})

    def test_ponto_errado_sai_e_e_listado(self):
        o, _ = m.marcos_2d(ADULTA)
        d = dict(o)
        d["boca"] = (d["boca"][0] + 70, d["boca"][1] - 30)
        aj, rel = m.alinhar(o, d)
        self.assertEqual(rel["fora"], ["boca"])
        self.assertLess(rel["erro_max_px"], 1e-6)
        self.assertGreater(rel["residuo_px"]["boca"], 50)
        _, simples = m.alinhar(o, d, robusto=False)
        self.assertEqual(simples["fora"], [])

    def test_marcos_so_de_um_lado_sao_avisados(self):
        o, _ = m.marcos_2d(ADULTA)
        d = {n: p for n, p in o.items() if n != "queixo"}
        _, rel = m.alinhar(o, d)
        self.assertIn("queixo", rel["faltando"])

    def test_medicao_dentro_da_regua(self):
        r = m.medir()
        self.assertLessEqual(r["robusto"]["mediana_px"], m.META_PX)
        self.assertLessEqual(r["robusto"]["pior_px"], 2 * m.META_PX)
        self.assertEqual(r["ponto_errado_detectado"], "12/12")
        self.assertGreater(r["simples"]["pior_px"], 20)  # sem consenso, um clique errado estraga


class AjusteManual(unittest.TestCase):
    def test_faixas_prendem_e_avisam(self):
        a = m.Ajuste(escala=50, opacidade=1.4, rotacao=10).validar()
        self.assertEqual((a.escala, a.opacidade), (20.0, 1.0))
        self.assertEqual(len(a.avisos), 2)
        with self.assertRaises(ValueError):
            m.Ajuste(dx=float("inf")).validar()

    def test_inverso(self):
        a = m.Ajuste(escala=0.7, rotacao=-33, dx=12, dy=-4)
        p = (13.5, -7.25)
        q = a.inverso(a.aplicar(p))
        self.assertAlmostEqual(q[0], p[0])
        self.assertAlmostEqual(q[1], p[1])


class Mistura(unittest.TestCase):
    def test_opacidade(self):
        self.assertEqual(m.misturar((0, 0, 0), (200, 100, 50), 0.5), (100, 50, 25))
        self.assertEqual(m.misturar((10, 20, 30), (200, 100, 50), 0.0), (10, 20, 30))
        self.assertEqual(m.misturar((0, 0, 0), (200, 100, 50, 0), 1.0), (0, 0, 0))


class Projecao(unittest.TestCase):
    def test_perspectiva_desloca_mais_que_a_meta(self):
        # por isso a sobreposição com o desenho plano usa a ortográfica
        self.assertGreater(m.diferenca_perspectiva(ADULTA, (30, 0, 0)), 10 * m.META_PX)
        self.assertLess(m.diferenca_perspectiva(ADULTA, (0, 0, 0)), m.diferenca_perspectiva(ADULTA, (30, 0, 0)))


if __name__ == "__main__":
    unittest.main()
