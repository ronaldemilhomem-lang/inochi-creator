"""D02 (rascunho): espelhar deformações entre pares, com caixa normalizada e eixo."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import d02_espelhar as m  # noqa: E402

QUAD = [[0, 0], [10, 0], [10, 10], [0, 10]]
TRIS = [0, 1, 2, 0, 2, 3]


class Transferir(unittest.TestCase):
    def test_aceite_r07(self):
        r = m.caso_aceite()
        self.assertLessEqual(r["caixa"]["erro_max_px"], 2)
        self.assertEqual(r["caixa"]["fora_da_malha"], 0)
        # o modo de hoje (origem local) erra mais que o aceite e cai fora da malha
        self.assertGreater(r["origem"]["erro_max_px"], 2)
        self.assertGreater(r["origem"]["fora_da_malha"], 0)

    def test_deslocamento_para_o_lado_vira(self):
        off = [[2, 0]] * 4  # origem anda 2 px para a direita
        r = m.transferir(QUAD, TRIS, off, QUAD, "caixa")
        for o in r["offsets"]:
            self.assertAlmostEqual(o[0], -2)
            self.assertAlmostEqual(o[1], 0)

    def test_eixo_do_modelo(self):
        # peça E em x=+50 e peça D em x=-50 (posição no modelo), mesmas malhas locais espelhadas
        esq = [[0, 0], [10, 0], [10, 10], [0, 10]]
        dir_ = [[-p[0], p[1]] for p in esq]
        off = [[0, 0], [0, 0], [0, 3], [0, 3]]  # canto de baixo direito e esquerdo descem
        r = m.transferir(esq, TRIS, off, dir_, "eixo", orig_pos=(50, 0), dest_pos=(-50, 0), eixo_x=0)
        self.assertEqual(r["fora_da_malha"], 0)
        for p, o in zip(dir_, r["offsets"]):
            self.assertAlmostEqual(o[1], 3 if p[1] == 10 else 0)

    def test_fora_da_malha_e_contado(self):
        longe = [[100, 100]]
        r = m.transferir(QUAD, TRIS, [[0, 0]] * 4, longe, "origem")
        self.assertEqual(r["fora_da_malha"], 1)


class Parear(unittest.TestCase):
    def test_pares_sem_par_e_centrais(self):
        camadas = [
            {"nome": "Head/Eye_L", "centro_x": 600, "largura": 1000},
            {"nome": "Head/Eye_R", "centro_x": 400, "largura": 1000},
            {"nome": "Head/Brow L", "centro_x": 600, "largura": 1000},
            {"nome": "Head/Mouth", "centro_x": 500, "largura": 1000},
            {"nome": "Layer 9", "centro_x": 500, "largura": 1000},
        ]
        r = m.parear(camadas)
        self.assertEqual(r["pares"], [{"papel": "olho", "esq": "Head/Eye_L", "dir": "Head/Eye_R"}])
        self.assertEqual({s["nome"] for s in r["sem_par"]}, {"Head/Brow L", "Layer 9"})
        self.assertEqual(r["centrais"], ["Head/Mouth"])


class Lacunas(unittest.TestCase):
    def test_real_ok(self):
        self.assertEqual(m.conferir(json.loads(m.DOC.read_text(encoding="utf-8"))), [])

    def test_trecho_que_sumiu_reprova(self):
        d = json.loads(m.DOC.read_text(encoding="utf-8"))
        d["lacunas"][0]["trecho"] = "pt = espelharNaCaixa(pt);"
        self.assertTrue(any("não está mais" in e for e in m.conferir(d)))


if __name__ == "__main__":
    unittest.main()
