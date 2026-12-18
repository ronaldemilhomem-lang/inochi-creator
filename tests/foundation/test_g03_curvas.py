"""G03 (rascunho): curvas — linear, constante, Bézier, tangentes e limites."""
from fractions import Fraction
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import g01_linha_tempo as g1  # noqa: E402
import g02_chaves as g2  # noqa: E402
import g03_curvas as m  # noqa: E402

TQ = g1.tiques_por_quadro(Fraction(60))


class Curvas(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_linear_no_meio(self):
        c = m.Curva([m.Chave(0, 0.0, "linear"), m.Chave(10 * TQ, 1.0, "linear")])
        self.assertAlmostEqual(m.avaliar(c, 5 * TQ), 0.5)

    def test_bezier_limitado_nas_pontas_e_plano(self):
        c = m.Curva([m.Chave(0, 0.0), m.Chave(10 * TQ, 1.0)])
        self.assertEqual(m.inclinacao(c.chaves[0], "saida"), 0.0)
        self.assertAlmostEqual(m.avaliar(c, 5 * TQ), 0.5, places=9)

    def test_limitar_avisa_trecho(self):
        c = m.Curva([m.Chave(0, 0.9, modo="livre"), m.Chave(10 * TQ, 0.9, modo="livre")])
        c.chaves[0].saida = m.Alca(3 * TQ, 2.0)
        self.assertGreater(m.extremos(c)[1], 1.0)
        self.assertEqual(m.limitar(c, -1.0, 1.0), [0])
        self.assertLessEqual(m.extremos(c, 256)[1], 1.0 + 1e-9)

    def test_alca_ao_contrario_recusada(self):
        c = m.Curva([m.Chave(0, 0.0), m.Chave(10 * TQ, 1.0)])
        with self.assertRaises(g2.Recusado):
            m.arrastar_alca(c, 0, "saida", -5.0, 0.0)

    def test_legado_misto_vira_quadro_a_quadro(self):
        c = m.Curva([m.Chave(0, 0.0, "constante"), m.Chave(5 * TQ, 1.0, "linear"), m.Chave(10 * TQ, 0.0)])
        p = m.para_legado(c, Fraction(60))
        self.assertEqual(len(p["frames"]), 11)
        self.assertTrue(p["perdas"])

    def test_so_constante_vira_stepped_com_aviso(self):
        c = m.Curva([m.Chave(0, 0.0, "constante"), m.Chave(5 * TQ, 1.0, "constante")])
        p = m.para_legado(c, Fraction(60))
        self.assertEqual(p["modo"], "Stepped")
        self.assertTrue(p["perdas"])


if __name__ == "__main__":
    unittest.main()
