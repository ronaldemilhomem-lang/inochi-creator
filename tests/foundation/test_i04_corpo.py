"""I04 (rascunho): corpo com calibração, oclusão e confiança."""
import math
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import i04_corpo as m  # noqa: E402


def cal():
    rng = random.Random(2)
    return m.calibrar([m.corpo_sintetico(k / 30, rng=rng) for k in range(60)])


class Corpo(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_recusa_explica(self):
        rng = random.Random(1)
        with self.assertRaises(m.CalibracaoRecusada) as c:
            m.calibrar([m.corpo_sintetico(k / 30, giro=40, rng=rng) for k in range(60)])
        self.assertIn("de frente", str(c.exception))

    def test_visibilidade_sozinha_nao_basta(self):
        conf = m.Confianca()
        q = m.corpo_sintetico(0.0, fora=(m.PULSO_E,))
        q["pontos"][m.PULSO_E]["vis"] = 0.99   # MediaPipe diz visível, mas está fora da imagem
        self.assertEqual(conf.avaliar(q, 0.0)[m.PULSO_E], "fora da imagem")

    def test_sem_calibracao_nao_quebra(self):
        c = m.Corpo(None)
        out = c.processar(m.corpo_sintetico(0.0), 0.0)
        self.assertTrue(all(math.isfinite(v) for v in out["angulos"].values()))

    def test_ninguem_desde_o_inicio(self):
        c = m.Corpo(cal())
        for k in range(30):
            out = c.processar(None, k / 30)
        self.assertEqual(out["angulos"], m.NEUTRO)

    def test_catalogo_na_faixa(self):
        c = m.Corpo(cal())
        v = c.para_catalogo({**m.NEUTRO, "tronco_giro": 90.0, "ombro_e": 400.0, "cotovelo_d": -20.0})
        self.assertEqual(v["corpo.angulo_x"], -1.0)
        self.assertEqual(v["rig.braco_d"], 1.0)
        self.assertEqual(v["rig.antebraco_e"], 0.0)

    def test_taxa_de_oclusao(self):
        self.assertLess(m.taxa_oclusao(20), 0.02)


if __name__ == "__main__":
    unittest.main()
