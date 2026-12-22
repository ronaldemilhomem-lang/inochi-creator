"""B03/B04: layouts dos quatro espaços seguem a U04 e cobrem todos os painéis do editor."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import b03_layouts as m  # noqa: E402


def doc():
    return json.loads(m.LAYOUTS.read_text(encoding="utf-8"))


class Layouts(unittest.TestCase):
    def test_real_ok(self):
        self.assertEqual(m.conferir(doc()), [])

    def test_retangulos_cobrem_a_janela(self):
        for e in doc()["espacos"].values():
            area = sum(w * h for x, y, w, h in set(m.retangulos(e["arvore"]).values()))
            self.assertAlmostEqual(area, 1.0)

    def test_painel_sem_lugar_e_inventado(self):
        d = doc(); d["espacos"]["rig"]["ocultos"].remove("Tracking")
        self.assertTrue(any("sem lugar" in e for e in m.conferir(d)))
        d = doc(); d["espacos"]["rig"]["ocultos"].append("Fantasma")
        self.assertTrue(any("não existe" in e for e in m.conferir(d)))

    def test_editor_igual_ao_mapa(self):
        d = doc(); d["espacos"]["rig"]["arvore"]["fracao"] = 0.2
        self.assertTrue(any("diferente da do mapa" in e for e in m.conferir(d)))

    def test_regras_u04(self):
        d = doc(); arv = d["espacos"]["modelagem"]["arvore"]
        arv["a"], arv["resto"]["a"] = arv["resto"]["a"], arv["a"]   # troca esquerda e direita
        erros = m.conferir(d)
        self.assertTrue(any("esquerda da visão" in e for e in erros))
        d = doc(); d["espacos"]["rig"]["ocultos"].remove("Timeline")
        d["espacos"]["rig"]["arvore"]["a"]["paineis"].append("Timeline")
        self.assertTrue(any("só no espaço Animação" in e for e in m.conferir(d)))


if __name__ == "__main__":
    unittest.main()
