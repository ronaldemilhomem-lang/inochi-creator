"""J04 (rascunho): exportação legada com lista de perdas, conferida contra o skinning exato."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import j04_compat as m  # noqa: E402
import d06_pesos as d6  # noqa: E402
import h04_distorcao as h4  # noqa: E402


class Regras(unittest.TestCase):
    def test_conferir(self):
        erros, _ = m.conferir()
        self.assertEqual(erros, [])

    def test_pesos_iguais_ao_sdk(self):
        ts = m._uniforme(17)
        ap = [(t + 1) / 2 for t in ts]
        vals = [[[[float(i * i), 0.0]]] for i in range(17)]
        for n in (0.0, 0.013, 0.5, 0.97, 1.0):
            w = m._pesos_cubic(ap, n)
            a = sum(wi * vals[i][0][0][0] for i, wi in w.items())
            b = h4.interpolar({"axis_points": [ap, [0.0]]}, {"values": vals, "interpolate_mode": "Cubic"}, n)[0][0]
            self.assertAlmostEqual(a, b, places=9)

    def test_neutro_e_extremos_exatos(self):
        rig, par, partes, _ = d6.exemplo()
        pos, lin = partes["braco-e"]
        pl = d6.plano(rig, par, "braco-e", lin)
        bk = m.bake(rig, par, pl, lin, pos)
        for v in ({}, {"antebraco-e": -1.0}, {"antebraco-e": 1.0}):
            ex = d6.skin(rig, lin, pos, d6.desvios_de(par, v))
            leg = m.legado(rig, par, pl, bk, pos, v)
            self.assertLess(max(math.dist(a, b) for a, b in zip(ex, leg)), 1e-6)

    def test_ajuste_melhora_a_dobra(self):
        novo, velho = m.comparar(), m.comparar("uniforme")
        self.assertLess(novo["braco-e"]["erro_px"], velho["braco-e"]["erro_px"] * 0.6)

    def test_ik_vira_perda_na_lista(self):
        _, rel = m.conferir()
        itens = {i["o_que"]: i for i in rel["exportacao_legada"]["itens"]}
        self.assertEqual(itens["ossos da peça braco-d"]["estado"], "perda")
        self.assertTrue(any("IK" in d for d in itens["ossos da peça braco-d"]["detalhe"]))


if __name__ == "__main__":
    unittest.main()
