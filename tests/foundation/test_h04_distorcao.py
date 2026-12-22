"""H04 (rascunho): detectar distorção (inversão, alongamento, simetria)."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import h04_distorcao as m  # noqa: E402
import q01_fixtures as q1  # noqa: E402


def codigos(nome):
    return {p["codigo"]: p for p in m.varrer(m.casos()[nome][0])}


class Distorcao(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_limpo_e_simetrico_nao_acusam(self):
        self.assertEqual(codigos("limpo"), {})
        self.assertEqual(codigos("simetrico"), {})

    def test_cubico_inverte_so_entre_chaves(self):
        p = codigos("cubico_entre_chaves")["D01"]
        self.assertEqual(p["gravidade"], m.ERRO)
        self.assertTrue(p["entre_chaves"])
        # o mesmo modelo em Linear não inverte
        mod = m.casos()["cubico_entre_chaves"][0]
        mod["param"][0]["bindings"][0]["interpolate_mode"] = "Linear"
        self.assertNotIn("D01", {x["codigo"] for x in m.varrer(mod)})

    def test_soma_de_parametros(self):
        p = codigos("soma_inverte")["D01"]
        self.assertTrue(p["combinacao"])
        self.assertEqual(set(p["pior"]), {"A", "B"})

    def test_assimetria_diz_os_dois_lados(self):
        p = codigos("assimetrico")["S01"]
        self.assertIn("olho esq", p["onde"])
        self.assertIn("olho dir", p["onde"])

    def test_parametro_de_giro_x_fica_de_fora(self):
        mod = m.casos()["assimetrico"][0]
        mod["param"][0]["name"] = "Angle X"
        self.assertEqual(codigos_mod(mod), set())

    def test_arquivo_com_estrutura_ruim_pede_h03(self):
        mod, tex = q1.make_model("h04", 5, 0.4)
        mod["param"][0]["axis_points"][0] = [0, 0, 1]
        self.assertEqual([p["codigo"] for p in m.varrer_arquivo(q1.pack_model(mod, tex))], ["H03"])


def codigos_mod(mod):
    return {p["codigo"] for p in m.varrer(mod)}


if __name__ == "__main__":
    unittest.main()
