"""F05 (rascunho): elasticidade, amortecimento e estabilidade do solver."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import f01_fisica as f1  # noqa: E402
import f05_solver as m  # noqa: E402


class Solver(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_repouso_negativo_quando_mola_mais_mole_que_balanco(self):
        L = 150.0
        self.assertGreater(m.repouso_sdk(L, 1.1 * m.f_balanco(L)), 0)
        self.assertLess(m.repouso_sdk(L, 0.9 * m.f_balanco(L)), 0)

    def test_estica_fora_da_faixa_e_erro(self):
        with self.assertRaises(ValueError):
            m.f_mola_por_estica(150.0, 0.6)

    def test_zeta_por_passa(self):
        self.assertEqual(m.zeta_por_passa(0), 1.0)
        self.assertAlmostEqual(m.zeta_por_passa(100 * math.exp(-math.pi / math.sqrt(3))), 0.5, places=9)
        with self.assertRaises(ValueError):
            m.zeta_por_passa(100)

    def test_original_sem_amortecimento_ainda_tem_forca(self):
        cfg = {"mola": True, "comprimento": 150.0, "frequencia": 3.0, "amort": 0.0}
        s = [100.0, 100.0, 0.0, 500.0]
        self.assertNotEqual(m.forca_amortecimento(cfg, s, corrigida=False), (0.0, 0.0))
        self.assertEqual(m.forca_amortecimento(cfg, s, corrigida=True), (-0.0, -0.0))

    def test_ajustar_avisa_e_nunca_cala(self):
        c, n, avisos = m.ajustar({"mola": True, "comprimento": 0.2, "frequencia": 0.01, "amort": 9})
        self.assertEqual(c["comprimento"], m.L_MIN)
        self.assertEqual(c["amort"], m.ZETA_FAIXA[1])
        self.assertGreaterEqual(len(avisos), 3)
        self.assertLessEqual(n, m.SUBPASSOS_MAX)
        c, n, avisos = m.ajustar({"mola": False, "comprimento": 150.0, "frequencia": 1.0, "amort": 0.5})
        self.assertEqual((n, avisos), (1, []))

    def test_mola_dura_pede_subpassos(self):
        cfg = {"mola": True, "comprimento": 1.0, "frequencia": 78.0, "amort": 2.0}
        self.assertGreater(m.subpassos(cfg), 1)
        self.assertLessEqual(m.amplificacao_passo(cfg, m.PASSO / m.subpassos(cfg)), 1 + 1e-12)

    def test_sugestao_compat_estavel(self):
        cfg = {"mola": False, "comprimento": 0.5, "frequencia": 1.0, "amort": 2.0}  # trava na P09
        self.assertGreater(f1.amplificacao(cfg, 60), 1)
        s = m.sugerir_compat(cfg, 60)
        self.assertIsNotNone(s)
        self.assertLessEqual(f1.amplificacao(s, 60), 1 + 1e-9)
        self.assertIsNone(m.sugerir_compat({"mola": False, "comprimento": 150.0, "frequencia": 1.0, "amort": 0.5}, 60))


if __name__ == "__main__":
    unittest.main()
