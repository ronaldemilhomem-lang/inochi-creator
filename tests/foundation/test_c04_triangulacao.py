"""C04 (rascunho): ida e volta da malha pelo modelo de arestas do editor."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import c04_triangulacao as m  # noqa: E402


class IdaEVolta(unittest.TestCase):
    def test_quadrado_em_dois_volta_igual(self):
        r = m.ida_e_volta([0, 1, 2, 0, 2, 3])
        self.assertEqual((r["faces"], r["fantasmas"], r["perdidas"]), (2, 0, 0))

    def test_triangulo_com_ponto_dentro_ganha_fantasma(self):
        # 0,1,2 é o triângulo grande; 3 fica no meio: 3 faces, mas 0-1-2 também fecha
        r = m.ida_e_volta([0, 1, 3, 1, 2, 3, 2, 0, 3])
        self.assertEqual(r["fantasmas"], 1)
        self.assertEqual(r["exemplos_fantasma"], [[0, 1, 2]])

    def test_buraco_triangular_volta_preenchido(self):
        # quadrado externo 0-3, buraco triangular 4,5,6 no meio, triangulado em volta do buraco
        faces = [0, 1, 4, 1, 5, 4, 1, 2, 5, 2, 6, 5, 2, 3, 6, 3, 0, 6, 0, 4, 6]
        r = m.ida_e_volta(faces)
        self.assertIn([4, 5, 6], r["exemplos_fantasma"])

    def test_main_ida_e_volta_reprova_fantasma(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.json")
            Path(p).write_text(json.dumps({"indices": [0, 1, 3, 1, 2, 3, 2, 0, 3]}))
            self.assertEqual(m.main(["ida-e-volta", p]), 1)
            Path(p).write_text(json.dumps({"indices": [0, 1, 2, 0, 2, 3]}))
            self.assertEqual(m.main(["ida-e-volta", p]), 0)


class Lacunas(unittest.TestCase):
    def doc(self):
        return json.loads(m.DOC.read_text(encoding="utf-8"))

    def test_real_ok(self):
        self.assertEqual(m.conferir(self.doc()), [])

    def test_filtro_corrigido_reprova_a_lista(self):
        d = self.doc()
        g = next(x for x in d["lacunas"] if x["id"] == "filtro-intersecao")
        g["trecho"] = g["trecho"].replace("+0]],", "+1]],", 1)
        self.assertTrue(any("não está mais" in e for e in m.conferir(d)))

    def test_sem_aceite_reprova(self):
        d = self.doc(); d["aceite"] = []
        self.assertIn("sem aceite", m.conferir(d))


if __name__ == "__main__":
    unittest.main()
