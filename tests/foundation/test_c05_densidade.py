"""C05 (rascunho): densidade adaptativa e limite de vértices."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import c05_densidade as m  # noqa: E402

W = 128
OLHO = (70, 100, 30, 60)  # x0, x1, y0, y1 da região com traço


def disco(com_detalhe=True):
    img = []
    for y in range(W):
        linha = []
        for x in range(W):
            if (x - 64) ** 2 + (y - 64) ** 2 >= 60 ** 2:
                linha.append((0, 0, 0, 0))
            elif com_detalhe and OLHO[0] <= x < OLHO[1] and OLHO[2] <= y < OLHO[3]:
                v = 255 if ((x // 3) + (y // 3)) % 2 else 0
                linha.append((v, v, v, 255))
            else:
                linha.append((200, 150, 120, 255))
        img.append(linha)
    return img


def no_olho(xy):
    return sum(OLHO[0] <= x < OLHO[1] and OLHO[2] <= y < OLHO[3] for x, y in xy)


class Densidade(unittest.TestCase):
    def test_detalhe_puxa_pontos(self):
        liso, com = m.pontos(disco(False)), m.pontos(disco())
        self.assertGreater(com["pontos"], liso["pontos"])
        # a região do traço é 1/12 da peça e fica com mais pontos que a peça lisa inteira
        self.assertGreater(no_olho(com["xy"]), liso["pontos"])

    def test_nome_da_peca_adensa(self):
        cabelo, olho = m.pontos(disco(), "Cabelo"), m.pontos(disco(), "Olho esquerdo")
        self.assertEqual(cabelo["fator_nome"], 1.0)
        self.assertLess(olho["fator_nome"], 1.0)
        self.assertGreater(olho["pontos"], cabelo["pontos"])
        self.assertEqual(m.fator_do_nome("Mouth_open", m.regras()), m.regras()["fator_nome"])

    def test_limite_afrouxa_tudo(self):
        r = m.pontos(disco(), limite=15)
        self.assertTrue(r["dentro_do_limite"])
        self.assertLessEqual(r["pontos"], 15)
        self.assertGreater(r["folga_limite"], 1)
        self.assertGreater(no_olho(r["xy"]), 0)  # o detalhe não some inteiro

    def test_pontos_dentro_e_longe_da_borda(self):
        r = m.pontos(disco())
        smin = m.regras()["espacamento_min_px"]
        for x, y in r["xy"]:
            self.assertLess((x - 64) ** 2 + (y - 64) ** 2, (60 - smin / 2 + 1) ** 2)

    def test_deterministico(self):
        self.assertEqual(m.pontos(disco())["xy"], m.pontos(disco())["xy"])


class Lacunas(unittest.TestCase):
    def doc(self):
        return json.loads(m.DOC.read_text(encoding="utf-8"))

    def test_real_ok(self):
        self.assertEqual(m.conferir(self.doc()), [])

    def test_limite_acima_de_16_bits_reprova(self):
        d = self.doc(); d["regras"]["limite_vertices"] = 70000
        self.assertTrue(any("16 bits" in e for e in m.conferir(d)))

    def test_minimo_maior_que_base_reprova(self):
        d = self.doc(); d["regras"]["espacamento_min_px"] = 40
        self.assertTrue(any("espacamento_min_px" in e for e in m.conferir(d)))


if __name__ == "__main__":
    unittest.main()
