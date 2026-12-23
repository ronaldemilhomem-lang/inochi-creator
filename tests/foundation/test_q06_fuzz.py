"""Q06: corpus do fuzz (determinístico, cada caso mexe no que diz) e a classificação do editor.
Abrir no editor fica no passo do CI no Windows."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import inx_inspect  # noqa: E402
import q06_fuzz as q06  # noqa: E402


class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = q06._sintetico()
        cls.casos = {c[0]: c for c in q06.casos(cls.base)}

    def test_conferir(self):
        self.assertEqual(q06.conferir(), [])

    def test_montar_desfaz_partes(self):
        p, t, r = q06.partes(self.base)
        self.assertEqual(q06.montar(p, t, r), self.base)

    def test_grupos(self):
        grupos = {c[1] for c in self.casos.values()}
        self.assertEqual(grupos, {"conteudo", "grande", "bytes"})

    def test_conteudo_continua_contener_valido(self):
        # os casos de conteúdo passam pelo leitor do contêiner: o que muda é o que vem dentro
        for cid in ("verts-texto", "indices-fora", "uuid-repetido", "parametro-sem-eixo", "tga-zero"):
            inx_inspect.inspect(self.casos[cid][3])

    def test_aninhamento_fundo(self):
        b = self.casos["aninhamento-20000"][3]
        self.assertGreater(b.count(b'"children":['), 20000)

    def test_cortes_sao_prefixos(self):
        for cid, c in self.casos.items():
            if cid.startswith("corte-"):
                self.assertTrue(self.base.startswith(c[3]))
                self.assertLess(len(c[3]), len(self.base))

    def test_conhecidos_bem_formado(self):
        doc = json.loads(q06.CONHECIDOS.read_text(encoding="utf-8"))
        for cid, v in doc["casos"].items():
            self.assertIn(cid, self.casos)
            self.assertIn(v["resultado"], ("caiu", "travou", "memoria"))
            self.assertTrue(v.get("proposta"))
        for cid, v in doc["corrigidos"].items():
            self.assertIn(cid, self.casos)
            self.assertNotIn(cid, doc["casos"])
            self.assertIn(v["resultado"], ("recusou", "abriu"))


if __name__ == "__main__":
    unittest.main()
