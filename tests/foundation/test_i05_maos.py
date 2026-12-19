"""I05 (rascunho): mãos com lateralidade, oclusão e limites."""
import math
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import i05_maos as m  # noqa: E402


class Maos(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_recusa_explica(self):
        rng = random.Random(1)
        with self.assertRaises(m.CalibracaoRecusada) as c:
            m.calibrar({"aberta": [m.mao_sintetica(0.0, rng=rng) for _ in range(30)],
                        "fechada": [m.mao_sintetica(0.1, rng=rng) for _ in range(30)]}, "e")
        self.assertIn("feche a mão", str(c.exception))

    def test_lado_na_imagem_crua_e_espelhada(self):
        self.assertEqual(m._lado_rotulo("Left", False), "e")
        self.assertEqual(m._lado_rotulo("Left", True), "d")

    def test_sem_calibracao_nao_quebra(self):
        mm = m.Maos()
        out = mm.processar(m._q(0.0, m.mao_sintetica(0.5)), 0.0)
        self.assertTrue(all(math.isfinite(v) for c in out["curvas"].values() for v in c.values()))

    def test_ninguem(self):
        mm = m.Maos()
        for k in range(30):
            out = mm.processar(m._q(k / 30), k / 30)
        self.assertEqual(out["gestos"], {"e": "nenhum", "d": "nenhum"})
        self.assertEqual(out["avisos"]["e"]["indicador"], "mão sumiu")

    def test_oclusao(self):
        taxa, falsos = m.taxa_oclusao(10)
        self.assertLess(taxa, 0.03)
        self.assertEqual(falsos, 0)

    def test_orcamento(self):
        o = m.orcamento(qps=30)
        self.assertFalse(o["opcoes"]["tudo no mesmo quadro, uma linha"]["cabe"])
        self.assertTrue(m.orcamento(qps=24)["opcoes"]["tudo no mesmo quadro, uma linha"]["cabe"])


if __name__ == "__main__":
    unittest.main()
