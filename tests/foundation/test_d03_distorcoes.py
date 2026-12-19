"""D03 (rascunho): suavização local com âncoras e portão que recusa piora."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import d03_distorcoes as m  # noqa: E402


class Casos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = m.casos()

    def test_dobra_local_desfeita(self):
        c = self.c["dobra_local"]
        self.assertTrue(c["aceito"])
        self.assertEqual((c["antes"]["invertidos"], c["depois"]["invertidos"]), (2, 0))

    def test_pose_limpa_nao_muda(self):
        c = self.c["giro_limpo"]
        self.assertFalse(c["aceito"])
        self.assertEqual(c["soltos"], 0)

    def test_dobra_pedida_vira_diagnostico(self):
        c = self.c["dobra_180_ancorada"]
        self.assertFalse(c["aceito"])
        self.assertGreater(c["ainda_invertidos"], 0)

    def test_ancoras_mantem_o_arrasto(self):
        c = self.c["metade_atrasada"]
        self.assertTrue(c["aceito"])
        self.assertEqual(c["depois"]["invertidos"], 0)
        self.assertEqual(c["borda_direita_dx"], [-12.0])


class Portao(unittest.TestCase):
    R = {"conformal_max": 4.0, "tolerancia": 0.05}

    def med(self, inv, area, p95, mx):
        return {"invertidos": inv, "razao_area_total": area, "conformal_p95": p95, "conformal_max": mx}

    def test_mais_inversao_recusa(self):
        ok, motivo = m.portao(self.med(1, 1, 1.2, 2), self.med(2, 1, 1.0, 1.5), self.R)
        self.assertFalse(ok)

    def test_desdobrar_esticando_demais_recusa(self):
        ok, motivo = m.portao(self.med(3, 1, 1.2, 2), self.med(0, 1, 1.5, 9), self.R)
        self.assertFalse(ok)
        self.assertIn("esticado", motivo)

    def test_sem_inversao_piorar_area_recusa(self):
        ok, motivo = m.portao(self.med(0, 1.0, 1.3, 2), self.med(0, 0.7, 1.1, 1.5), self.R)
        self.assertFalse(ok)
        self.assertIn("área", motivo)

    def test_sem_inversao_melhorar_aceita(self):
        ok, _ = m.portao(self.med(0, 1.0, 1.5, 2), self.med(0, 1.0, 1.2, 1.6), self.R)
        self.assertTrue(ok)


class Lacunas(unittest.TestCase):
    def test_real_ok(self):
        self.assertEqual(m.conferir(json.loads(m.DOC.read_text(encoding="utf-8"))), [])


if __name__ == "__main__":
    unittest.main()
