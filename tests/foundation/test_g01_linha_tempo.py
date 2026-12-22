"""G01 (rascunho): trilhas, zoom, marcadores e navegação da linha do tempo."""
from fractions import Fraction
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import g01_linha_tempo as m  # noqa: E402

NTSC = Fraction(30000, 1001)


class LinhaTempo(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_timecode_drop_frame(self):
        self.assertEqual(m.timecode(1799, NTSC), "00:00:59;29")
        self.assertEqual(m.timecode(1800, NTSC), "00:01:00;02")
        self.assertEqual(m.ler_tempo("00:01:00;02", NTSC), 1800)
        with self.assertRaises(ValueError):
            m.ler_tempo("00:01:00;01", NTSC)

    def test_ler_tempo_formatos(self):
        f = Fraction(24)
        self.assertEqual(m.ler_tempo("90", f), 90)
        self.assertEqual(m.ler_tempo("q12", f), 12)
        self.assertEqual(m.ler_tempo("1,5s", f), 36)
        self.assertEqual(m.ler_tempo("00:00:02:03", f), 51)
        with self.assertRaises(ValueError):
            m.ler_tempo("00:00:02;03", f)

    def test_taxa_que_nao_divide_e_erro(self):
        with self.assertRaises(ValueError):
            m.tiques_por_quadro(Fraction(997))  # 997 é primo e não divide 705.600.000

    def test_zoom_nao_depende_do_quadro(self):
        a = m.Vista(1000, m.quadro_para_tique(3600, Fraction(60)), Fraction(60))
        b = m.Vista(1000, m.quadro_para_tique(3600, Fraction(60)), Fraction(60))
        a.zoom(2, 400)
        b.zoom(1, 400)
        b.zoom(1, 400)
        self.assertAlmostEqual(a.tpp, b.tpp)
        self.assertAlmostEqual(a.inicio, b.inicio)

    def test_trilha_oculta_toca_e_solo_manda(self):
        t = m.Trilhas([m.Trilha("a", "A"), m.Trilha("b", "B", oculta=True)])
        self.assertEqual(len(t.tocam()), 2)
        t.trilhas[0].solo = True
        self.assertEqual([x.id for x in t.tocam()], ["a"])

    def test_faixa_invalida(self):
        ms = m.Marcadores(Fraction(60), m.quadro_para_tique(100, Fraction(60)))
        with self.assertRaises(ValueError):
            ms.faixa(500, 100)

    def test_atalhos_sem_conflito(self):
        self.assertEqual(m.conflitos_b02(), [])


if __name__ == "__main__":
    unittest.main()
