"""I02 (rascunho): calibração, suavização, perda e reconexão do rastreamento facial."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import i02_rosto as m  # noqa: E402

APP = {"giro": ("aceno", -1.0), "aceno": ("giro", 1.0), "inclinacao": ("inclinacao", -1.0)}


class Rosto(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_calibracao_de_app_normal(self):
        cal = m.calibrar(m.roteiro_calibracao())
        self.assertEqual(cal["mapa"], {e: (e, 1.0) for e in m.EIXOS})

    def test_recusa_diz_o_que_fazer(self):
        with self.assertRaises(m.CalibracaoRecusada) as c:
            m.calibrar(m.roteiro_calibracao(mexe_no_neutro=6.0))
        self.assertIn("fique parado", str(c.exception))
        r = m.roteiro_calibracao()
        del r["levante_queixo"]
        with self.assertRaises(m.CalibracaoRecusada):
            m.calibrar(r)

    def test_dois_passos_no_mesmo_eixo(self):
        r = m.roteiro_calibracao()
        r["levante_queixo"] = r["vire_esquerda"]
        with self.assertRaises(m.CalibracaoRecusada) as c:
            m.calibrar(r)
        self.assertIn("mesmo eixo", str(c.exception))

    def test_sem_olhos_fechados_usa_075(self):
        r = m.roteiro_calibracao()
        del r["feche_os_olhos"]
        cal = m.calibrar(r)
        self.assertEqual(cal["piscada_max"], {})
        a = m.aplicar_calibracao(m._amostra(0, 4, -3, 1, piscada=0.75), cal)
        self.assertAlmostEqual(a["canais"]["eyeBlinkLeft"], 1.0, delta=0.05)

    def test_sem_calibracao_funciona(self):
        ro = m.Rosto(None)
        primeiro = ro.processar(m._amostra(0.0, 15.0), 0.0)
        self.assertEqual(primeiro["cabeca.angulo_x"], 0.0)  # começa no neutro e entra em rampa
        for k in range(1, 12):
            out = ro.processar(m._amostra(k / 30, 15.0), k / 30)
        self.assertAlmostEqual(out["cabeca.angulo_x"], -0.5, places=6)  # espelhado, escala do catálogo

    def test_nunca_nan(self):
        ro = m.Rosto(m.calibrar(m.roteiro_calibracao(APP)))
        for k in range(60):
            out = ro.processar(m._amostra(k / 30, math.nan, estado="ok" if k % 7 else "perdido", app=APP), k / 30)
            self.assertTrue(all(math.isfinite(v) for v in out.values()))

    def test_one_euro_igual_ao_da_p13(self):
        f = m.UmEuro(0.5, 0.1, 1.0)
        self.assertEqual(f.filtrar(1.0, 1 / 30), 1.0)
        y = f.filtrar(2.0, 1 / 30)
        # conta à mão: dx = 30; dxa = a(1Hz)*30; corte = 0.5 + 0.1*dxa; y = 1 + a(corte)
        a1 = 1 / (1 + (1 / (2 * math.pi)) * 30)
        dxa = a1 * 30
        ac = 1 / (1 + (1 / (2 * math.pi * (0.5 + 0.1 * dxa))) * 30)
        self.assertAlmostEqual(y, 1 + ac, places=12)


if __name__ == "__main__":
    unittest.main()
