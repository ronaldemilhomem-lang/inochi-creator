"""D05 (rascunho): IK com limites, alvo inalcançável e estabilidade ao vivo."""
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import d05_ik as m  # noqa: E402
import p06_ossos as p6  # noqa: E402


class Rapido(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = m.medir(rapido=True)

    def test_limites_nunca_passam(self):
        for nome, x in self.r.items():
            for met, v in x["parados"].items():
                if met != "alvos":
                    self.assertLess(v["excesso_limite_max"], 1e-9, (nome, met))

    def test_politica_sem_salto_acima_de_30(self):
        for nome, x in self.r.items():
            self.assertEqual(x["ao_vivo"]["politica"]["quadros_acima_30"], 0, nome)

    def test_ccd_salta_no_braco3_como_na_p06(self):
        self.assertGreater(self.r["braco3"]["ao_vivo"]["ccd"]["maior_salto_graus"], 30)

    def test_inalcancavel_aponta_para_o_alvo(self):
        for nome, x in self.r.items():
            self.assertLess(x["inalcancavel_desvio_graus"]["politica"], 1.0, nome)

    def test_partidas_extras_nao_pioram(self):
        for nome, x in self.r.items():
            self.assertGreaterEqual(x["parados"]["ccd+partidas"]["atingiu_1px"], x["parados"]["ccd"]["atingiu_1px"])


class Unidade(unittest.TestCase):
    def test_teto_por_quadro(self):
        skel = p6.SKELETONS["braco3"]
        d0 = [0.0, 0.0, 0.0]
        d = m.com_passo(skel, d0, [math.pi / 2, 1.0, 0.5], 20)
        self.assertAlmostEqual(d[0], 20 * m.DEG)

    def test_medicao_registrada(self):
        doc = json.loads((ROOT / "docs/d05/medicao.json").read_text(encoding="utf-8"))
        self.assertEqual(set(doc["resultado"]), {"braco3", "cauda6"})


if __name__ == "__main__":
    unittest.main()
