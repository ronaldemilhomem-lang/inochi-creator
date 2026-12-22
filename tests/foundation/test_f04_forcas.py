"""F04 (rascunho): forças que somam a aceleração real, setas honestas, pivô e resposta."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import f02_predefinicoes as f2  # noqa: E402
import f03_vento as f3  # noqa: E402
import f04_forcas as m  # noqa: E402


class Forcas(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_parado_no_repouso_resultante_zero(self):
        p = f3.Pendulo(150, 0.5, f3.Ambiente(vento=(0.2, 0)))
        for _ in range(int(8 / f3.PASSO)):
            p.tick(f3.PASSO)
        f = m.forcas(p)
        self.assertLess(math.hypot(*f["resultante"]), 1e-3 * m.G)
        self.assertLess(abs(m.pivo(p)["desvio_graus"]), 0.05)

    def test_sem_vento_nao_ha_seta_de_vento(self):
        p = f3.Pendulo(150, 0.5, f3.Ambiente())
        p.bob = (-math.sin(0.3) * 150, math.cos(0.3) * 150)
        p.tick(f3.PASSO)
        nomes = {s["nome"] for s in m.setas(p.bob, m.forcas(p), p.L)}
        self.assertNotIn("vento", nomes)
        self.assertIn("gravidade", nomes)

    def test_amortecimento_contra_o_movimento(self):
        p = f3.Pendulo(150, 0.5, f3.Ambiente())
        p.w = 2.0
        a = m.forcas(p)["amortecimento"]
        t_ = (-math.cos(p.th), -math.sin(p.th))
        self.assertLess(a[0] * t_[0] + a[1] * t_[1], 0)


class Setas(unittest.TestCase):
    def test_escala_teto_e_minimo(self):
        s = {x["nome"]: x for x in m.setas((10, 10), {"gravidade": (0, m.G), "vento": (m.G * 0.5, 0),
                                                       "resultante": (0, -9 * m.G), "tracao": (1e-6, 0)}, 200)}
        self.assertAlmostEqual(s["gravidade"]["ate"][1] - 10, 100)
        self.assertAlmostEqual(s["vento"]["ate"][0] - 10, 50)
        self.assertTrue(s["resultante"]["cortada"])
        self.assertAlmostEqual(10 - s["resultante"]["ate"][1], 300)
        self.assertNotIn("tracao", s)


class Resposta(unittest.TestCase):
    def test_bate_com_a_conta_da_f02(self):
        cfg = f2.no("franja", 400)
        r = m.resposta(cfg)
        lin = f2.resposta(cfg)
        self.assertLess(abs(r["passa_pct"] - lin["passa_pct"]), 2.5)
        self.assertLess(abs(r["assenta_s"] - lin["assenta_s"]), 0.3)
        self.assertEqual(len(r["t"]), len(r["angulo"]))


if __name__ == "__main__":
    unittest.main()
