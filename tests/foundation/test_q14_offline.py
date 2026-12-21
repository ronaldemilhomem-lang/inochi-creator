import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "tools"))

import q14_offline as q14  # noqa: E402

CONFIG = 'enum INC_SITE_URI = "https://exemplo.org/";\n'


def _arvore(td: str, codigo: str) -> Path:
    raiz = Path(td)
    (raiz / "source/creator").mkdir(parents=True)
    (raiz / "source/creator/config.d").write_text(CONFIG, encoding="utf-8")
    (raiz / "source/creator/x.d").write_text(codigo, encoding="utf-8")
    return raiz


class Q14Tests(unittest.TestCase):
    def test_fonte_do_editor_passa(self):
        resumo, erros = q14.conferir_fonte()
        self.assertEqual(erros, [])
        self.assertGreater(resumo["links_com_clique"], 10)

    def test_link_sem_clique_reprova(self):
        with tempfile.TemporaryDirectory() as td:
            raiz = _arvore(td, "void f() {\n    a();\n    b();\n    c();\n    incOpenLink(INC_SITE_URI);\n}\n")
            _, erros = q14.conferir_fonte(raiz)
        self.assertTrue(any("sem clique" in e for e in erros))

    def test_link_com_botao_passa(self):
        with tempfile.TemporaryDirectory() as td:
            raiz = _arvore(td, 'void f() {\n    if (igButton("Site")) {\n        incOpenLink(INC_SITE_URI);\n    }\n}\n')
            _, erros = q14.conferir_fonte(raiz)
        self.assertFalse(any("x.d" in e for e in erros))

    def test_endereco_fora_de_link_reprova(self):
        with tempfile.TemporaryDirectory() as td:
            raiz = _arvore(td, 'void f() {\n    baixar("https://exemplo.org/modelo.task");\n}\n')
            _, erros = q14.conferir_fonte(raiz)
        self.assertTrue(any("fora de link ou texto" in e for e in erros))

    def test_constante_de_endereco_fora_de_link_reprova(self):
        with tempfile.TemporaryDirectory() as td:
            raiz = _arvore(td, "void f() {\n    auto u = INC_SITE_URI;\n}\n")
            _, erros = q14.conferir_fonte(raiz)
        self.assertTrue(any("usado fora de link" in e for e in erros))

    def test_enderecos_locais(self):
        self.assertTrue(q14._local("127.0.0.1:5000"))
        self.assertTrue(q14._local("[::1]:80"))
        self.assertFalse(q14._local("20.1.2.3:443"))


if __name__ == "__main__":
    unittest.main()
