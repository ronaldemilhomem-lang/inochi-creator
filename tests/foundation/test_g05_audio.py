"""G05 (rascunho): forma de onda, seek e relógio mestre."""
from fractions import Fraction
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import g05_audio as m  # noqa: E402


class Audio(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_taxas_dividem_o_tique(self):
        self.assertEqual(m.tiques_por_amostra(44100), 16000)
        self.assertEqual(m.tiques_por_amostra(48000), 14700)
        with self.assertRaises(ValueError):
            m.tiques_por_amostra(44101)

    def test_amostras_do_quadro_cobrem_sem_buraco(self):
        fps = Fraction(30000, 1001)
        fim = 0
        for i in range(100):
            a, b = m.amostras_do_quadro(i, fps, 44100)
            self.assertEqual(a, fim)
            self.assertIn(b - a, (1471, 1472))
            fim = b

    def test_onda_curta(self):
        o = m.Onda([0.1, -0.5, 0.3])
        self.assertEqual(o.faixa(0, 3), (-0.5, 0.3))
        self.assertIsNone(o.faixa(3, 5))

    def test_relogio_nunca_volta(self):
        r = m.RelogioAudio(48000)
        r.callback(0.0, 480)
        p1 = r.posicao(0.009)
        r.callback(0.012, 480)  # callback atrasado
        self.assertGreaterEqual(r.posicao(0.0121), p1)

    def test_relogio_mestre_10_min(self):
        s = m.simular(semente=3)
        self.assertLessEqual(s["pior_mestre_ms"], 1000 / 60)
        self.assertEqual(s["para_tras"], 0)


if __name__ == "__main__":
    unittest.main()
