"""G06 (rascunho): visemas editáveis e saída para os parâmetros da boca."""
from fractions import Fraction
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import g02_chaves as g2  # noqa: E402
import g06_visemas as m  # noqa: E402

S = m.TQ_S


class Visemas(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_trilha_com_buraco_recusada(self):
        with self.assertRaises(g2.Recusado):
            m.Trilha([(0, S // 10, "X"), (S // 5, S // 2, "A")])

    def test_trocar_e_desfazer(self):
        t = m.Trilha([(0, S // 10, "X"), (S // 10, S // 5, "D"), (S // 5, S // 2, "X")])
        t.trocar(1, "A")
        self.assertEqual(t.forma_em(S // 8), "A")
        t.desfazer()
        self.assertEqual(t.forma_em(S // 8), "D")

    def test_trechos_iguais_se_juntam(self):
        t = m.Trilha([(0, S // 10, "X"), (S // 10, S // 5, "D"), (S // 5, S // 2, "X")])
        t.trocar(1, "X")
        self.assertEqual(t.segs, [(0, S // 2, "X")])

    def test_fronteira_respeita_10_ms(self):
        t = m.Trilha([(0, S // 10, "X"), (S // 10, S // 5, "D")])
        with self.assertRaises(g2.Recusado):
            t.mover_fronteira(1, S // 5 - S // 1000)

    def test_fechamento_curto_aparece_a_24_fps(self):
        # A de 25 ms entre dois quadros de 24 FPS (41,7 ms): sem a regra, sumiria
        a = S * 50 // 1000
        t = m.Trilha([(0, a, "D"), (a, a + S * 25 // 1000, "A"), (a + S * 25 // 1000, S // 4, "D")])
        vals = m.para_parametros(t, Fraction(24))
        self.assertIn(0.0, [v[0] for v in vals])

    def test_depois_do_fim_e_repouso(self):
        t = m.Trilha([(0, S // 10, "D")])
        self.assertEqual(t.forma_em(S), "X")


if __name__ == "__main__":
    unittest.main()
