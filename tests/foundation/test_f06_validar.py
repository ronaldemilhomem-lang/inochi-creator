"""F06 (rascunho): runtime estendido com FPS variados, pausas e casos extremos."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import f03_vento as f3  # noqa: E402
import f06_validar as m  # noqa: E402


def pend():
    return f3.Pendulo(150.0, 0.35, f3.Ambiente())


class Validar(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_pausa_nao_anda(self):
        rt = m.Runtime(pend())
        for i in range(1, 31):
            rt.quadro(1 / 60, m.ancora_balanco(i / 60))
        antes, passos = rt.sis.bob, rt.passos
        for _ in range(50):
            rt.quadro(0.0, m.ancora_balanco(0.5))
        self.assertEqual((rt.sis.bob, rt.passos), (antes, passos))

    def test_engasgo_tem_teto_e_aviso(self):
        rt = m.Runtime(pend())
        _, avisos = rt.quadro(3.0, (10.0, 0.0))
        self.assertEqual(rt.passos, m.PASSOS_MAX_QUADRO)
        self.assertTrue(avisos)

    def test_relogio_voltando_nao_mexe(self):
        rt = m.Runtime(pend())
        rt.quadro(1 / 60, (20.0, 0.0))
        b = rt.sis.bob
        _, avisos = rt.quadro(-1.0, (20.0, 0.0))
        self.assertEqual(rt.sis.bob, b)
        self.assertTrue(avisos)

    def test_ancora_nan_ignorada(self):
        rt = m.Runtime(pend())
        bob, avisos = rt.quadro(1 / 60, (math.nan, 0.0))
        self.assertTrue(avisos)
        self.assertTrue(all(map(math.isfinite, bob)))

    def test_resto_do_quadro_nao_altera_estado(self):
        rt = m.Runtime(pend())
        rt.quadro(0.003, (30.0, 0.0))  # menos que um passo: só prévia
        self.assertEqual(rt.passos, 0)
        self.assertAlmostEqual(rt.acc, 0.003)

    def test_estendido_varia_menos_que_compat(self):
        r = m.resumo()
        for fps in (24, 30, 60):
            self.assertLess(r["desvio_graus_mola"][fps], r["desvio_graus_mola_compat"][fps])


if __name__ == "__main__":
    unittest.main()
