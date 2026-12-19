"""C06 (rascunho): validador de malha e correção automática."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import c06_malha as m  # noqa: E402

QUAD = [[0, 0], [10, 0], [10, 10], [0, 10]]


class Validar(unittest.TestCase):
    def test_quadrado_valido(self):
        r = m.validar(QUAD, [0, 1, 2, 0, 2, 3])
        self.assertTrue(r["valida"])
        self.assertEqual(r["avisos"], {})

    def test_indices(self):
        r = m.validar(QUAD, [0, 1, 2, 0, 2])
        self.assertIn("contagem_indices", r["erros"])
        r = m.validar(QUAD, [0, 1, 7])
        self.assertEqual(r["erros"]["indice_fora"], [0])

    def test_degenerado_por_area_e_por_vertice_repetido(self):
        v = QUAD + [[5, 0]]  # 4 fica na aresta 0-1
        r = m.validar(v, [0, 4, 1, 0, 0, 2])
        self.assertEqual(r["erros"]["degenerado"], [0, 1])

    def test_winding_misto_e_aviso(self):
        r = m.validar(QUAD, [0, 1, 2, 0, 3, 2])
        self.assertTrue(r["valida"])
        self.assertIn("winding_misto", r["avisos"])

    def test_sobreposicao_por_cruzamento_e_por_vertice_dentro(self):
        r = m.validar(QUAD, [0, 1, 2, 1, 2, 3])  # as duas diagonais
        self.assertEqual(r["erros"]["sobreposicao"], [[0, 1]])
        v = [[0, 0], [10, 0], [0, 10], [2, 2]]
        r = m.validar(v, [0, 1, 2, 0, 1, 3])  # o pequeno inteiro dentro do grande
        self.assertIn("sobreposicao", r["erros"])

    def test_vizinhos_por_aresta_nao_sobrepoem(self):
        v = [[0, 0], [10, 0], [10, 10], [0, 10], [5, 5]]
        r = m.validar(v, [0, 1, 4, 1, 2, 4, 2, 3, 4, 3, 0, 4])
        self.assertTrue(r["valida"], r)

    def test_aresta_nao_manifold(self):
        v = [[0, 0], [10, 0], [5, 5], [5, -5], [5, 10]]
        r = m.validar(v, [0, 1, 2, 0, 3, 1, 0, 1, 4])
        self.assertIn([0, 1], r["erros"]["aresta_nao_manifold"])

    def test_soltos_iguais_repetidos_e_limite(self):
        v = QUAD + [[50, 50], [10, 10]]
        r = m.validar(v, [0, 1, 2, 0, 2, 3, 2, 0, 1], limite=5)
        self.assertEqual(r["avisos"]["vertice_solto"], [4, 5])
        self.assertEqual(r["avisos"]["vertices_iguais"], [[2, 5]])
        self.assertEqual(r["avisos"]["triangulo_repetido"], [2])
        self.assertIn("acima_do_limite", r["erros"])


class Corrigir(unittest.TestCase):
    def test_corrige_e_remapeia(self):
        v = [[99, 99]] + QUAD + [[5, 0]]
        idx = [1, 2, 3, 1, 4, 3, 1, 5, 2, 1, 2, 3]  # bom, winding trocado, degenerado, repetido
        c = m.corrigir(v, idx)
        self.assertEqual(c["mapa"], [None, 0, 1, 2, 3, None])
        r = m.validar(c["vertices"], c["indices"])
        self.assertTrue(r["valida"])
        self.assertEqual(r["avisos"], {})
        self.assertEqual(c["indices"], [0, 1, 2, 0, 2, 3])


class Lacunas(unittest.TestCase):
    def doc(self):
        return json.loads(m.DOC.read_text(encoding="utf-8"))

    def test_real_ok(self):
        self.assertEqual(m.conferir(self.doc()), [])

    def test_regras_desalinhadas_reprovam(self):
        d = self.doc(); d["regras"]["erros"].remove("sobreposicao")
        self.assertTrue(any("regras" in e for e in m.conferir(d)))


if __name__ == "__main__":
    unittest.main()
