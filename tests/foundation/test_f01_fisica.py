"""F01 (rascunho): modelo de tempo do SDK, aviso de instabilidade contra a linha de base e relógio seguro."""
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import f01_fisica as m  # noqa: E402


class ModeloDeTempo(unittest.TestCase):
    def test_quadro_de_60fps(self):
        p = m.passos_sdk(1 / 60)
        self.assertEqual(len(p), 2)
        self.assertEqual(p[0], m.f32(0.01))
        self.assertAlmostEqual(sum(p), 1 / 60, places=6)

    def test_240fps_um_passo(self):
        self.assertEqual(len(m.passos_sdk(1 / 240)), 1)

    def test_teto_de_10s(self):
        p = m.passos_sdk(500.0)
        self.assertGreaterEqual(len(p), 999)
        self.assertAlmostEqual(sum(p), 10.0, places=3)

    def test_negativo_vira_passo_para_tras(self):
        self.assertEqual(m.passos_sdk(-502.0), [m.f32(-502.0)])


class Aviso(unittest.TestCase):
    def test_linha_de_base_sem_caso_perdido(self):
        self.assertEqual(m.conferir(), [])

    def test_casos_conhecidos(self):
        self.assertTrue(m.avisos({"mola": True, "frequencia": 20, "amort": 2}, 60))
        self.assertEqual(m.avisos({"mola": False, "comprimento": 100, "amort": 0.5}, 60), [])
        self.assertTrue(any("energia" in a for a in m.avisos({"mola": True, "frequencia": 2, "amort": 0}, 60)))
        self.assertTrue(any("comprimento 0" in a for a in m.avisos({"comprimento": 0}, 60)))

    def test_fps_alto_ajuda(self):
        cfg = {"mola": True, "frequencia": 20, "amort": 2}
        self.assertGreater(m.amplificacao(cfg, 60), 1)
        self.assertLessEqual(m.amplificacao(cfg, 240), 1 + 1e-9)

    def test_linha_de_base_registrada(self):
        b = json.loads(m.BASELINE.read_text(encoding="utf-8"))
        self.assertEqual(len(b["casos"]), 336)
        self.assertEqual(b["contagem"], {"diverge": 73, "nao_assenta": 27, "ok": 189, "trava": 47})
        self.assertEqual(len(b["sha256_saida_p09"]), 64)


class Relogio(unittest.TestCase):
    def test_normal_passa(self):
        self.assertEqual(m.relogio(1 / 60), (1 / 60, []))

    def test_volta_e_engasgo(self):
        dt, av = m.relogio(-502.0)
        self.assertEqual(dt, 0.0)
        self.assertIn("voltou", av[0])
        dt, av = m.relogio(3.0)
        self.assertEqual(dt, m.DT_MAX_SEGURO)
        self.assertIn("engasgo", av[0])
        dt, av = m.relogio(float("nan"))
        self.assertEqual(dt, 0.0)
        self.assertTrue(av)


class Lacunas(unittest.TestCase):
    def test_lacuna_que_some(self):
        doc = json.loads(m.LACUNAS.read_text(encoding="utf-8"))
        doc["lacunas"][0]["trecho"] = "não existe"
        self.assertTrue(m.b5.conferir(doc))


if __name__ == "__main__":
    unittest.main()
