"""C03 (rascunho): oráculo de topologia dos contornos e lista de lacunas."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import c03_contornos as m  # noqa: E402
import p04_corpus  # noqa: E402


def corpus(nome):
    _, w, h, f = p04_corpus.CASES[nome]
    return [list(r) for r in f(w, h)]


def grade(*linhas):
    return [[255 if c == "#" else 0 for c in l] for l in linhas]


class Topologia(unittest.TestCase):
    def esperar(self, nome, ilhas, buracos, niveis):
        r = m.extrair(corpus(nome))
        self.assertEqual((r["ilhas"], r["buracos"]), (ilhas, buracos), nome)
        self.assertEqual(sorted(a["nivel"] for a in r["aneis"]), niveis, nome)
        for a in r["aneis"]:
            self.assertEqual(a["autointersecoes"], 0, nome)
            self.assertLessEqual(len(a["pontos"]), a["pontos_brutos"])
        return r

    def test_corpus_p04(self):
        self.esperar("anel", 1, 1, [0, 1])
        self.esperar("ilhas", 3, 0, [0, 0, 0])
        r = self.esperar("buraco_com_ilha", 2, 1, [0, 1, 2])
        ilha = next(a for a in r["aneis"] if a["nivel"] == 2)
        self.assertEqual(r["aneis"][ilha["pai"]]["tipo"], "buraco")
        self.esperar("borda_fina", 2, 1, [0, 1, 2])  # moldura com furo e a diagonal dentro
        self.esperar("concavo", 1, 0, [0])
        self.esperar("vazio", 0, 0, [])
        self.esperar("cheio", 1, 0, [0])

    def test_ruido_some_pelo_filtro_de_area(self):
        # (o "ruido" da P04 leva 40 s só para gerar em Python; aqui um menor, determinístico)
        img = [[255 if (20 <= x < 44 and 20 <= y < 44) or (x * 7 + y * 13) % 29 == 0 else 0
                for x in range(64)] for y in range(64)]
        r = m.extrair(img)
        self.assertGreater(r["descartados_por_area"], 50)
        self.assertEqual(r["ilhas"], 1)
        self.assertGreaterEqual(r["aneis"][0]["area"], 576)  # o quadrado 24x24 continua

    def test_diagonal_fica_unida(self):
        r = m.extrair(grade("#.", ".#"), area_min=0)
        self.assertEqual(r["ilhas"], 1)

    def test_sela_de_buraco(self):
        # anel de 1 px com um canto só na diagonal: continua 1 ilha com 1 buraco
        r = m.extrair(grade("####.", "#..#.", "#..#.", "####.", "....."), area_min=0)
        self.assertEqual((r["ilhas"], r["buracos"]), (1, 1))

    def test_areas_exatas(self):
        r = m.extrair(grade("....", ".##.", ".##.", "...."), area_min=0)
        self.assertEqual(r["aneis"][0]["area"], 4)
        self.assertEqual(sorted(r["aneis"][0]["pontos"]), [[1, 1], [1, 3], [3, 1], [3, 3]])

    def test_limiar(self):
        a = [[10, 10], [10, 10]]
        self.assertEqual(m.extrair(a)["ilhas"], 0)
        self.assertEqual(m.extrair(a, limiar=1, area_min=0)["ilhas"], 1)


class Lacunas(unittest.TestCase):
    def doc(self):
        return json.loads(m.DOC.read_text(encoding="utf-8"))

    def test_real_ok(self):
        self.assertEqual(m.conferir(self.doc()), [])

    def test_eps_maior_que_margem_reprova(self):
        d = self.doc(); d["predefinicoes"]["Normal"]["eps_px"] = 3
        self.assertTrue(any("eps_px" in e for e in m.conferir(d)))

    def test_trecho_que_sumiu_reprova(self):
        d = self.doc(); d["lacunas"][0]["trecho"] = "ivt_contornos_extrair("
        self.assertTrue(any("não está mais" in e for e in m.conferir(d)))


if __name__ == "__main__":
    unittest.main()
