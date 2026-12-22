"""J05 (rascunho): superfície de processo, rede e link só cresce com revisão."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import j05_seguranca as m  # noqa: E402


class Regras(unittest.TestCase):
    def test_conferir(self):
        erros, rel = m.conferir()
        self.assertEqual(erros, [])
        self.assertTrue(rel["dependencias"]["todas_fixadas"])

    def _arvore(self, codigo: str, config: str = 'enum INC_INFO_WEBSITE_URI = "https://inochi2d.com/";'):
        d = tempfile.TemporaryDirectory()
        raiz = Path(d.name)
        (raiz / "source/creator").mkdir(parents=True)
        (raiz / "source/creator/config.d").write_text(config, encoding="utf-8")
        (raiz / "source/creator/novo.d").write_text(codigo, encoding="utf-8")
        return d, raiz

    def test_chamada_nova_reprova(self):
        for codigo in ('auto p = pipeShell("ffmpeg " ~ arquivo);', 'auto s = new UdpSocket();',
                       'incOpenLink(caminhoDoModelo);', 'system("rm -rf x".ptr);'):
            d, raiz = self._arvore(codigo)
            with d:
                _, erros = m.varrer_fonte(raiz)
                self.assertTrue(any("novo.d:1" in e for e in erros), codigo)

    def test_comentario_e_link_fixo_passam(self):
        d, raiz = self._arvore('// pipeShell("x")\nincOpenLink("https://inochi2d.com");\nincOpenLink(INC_INFO_WEBSITE_URI);')
        with d:
            achados, _ = m.varrer_fonte(raiz)
            self.assertFalse(any(a["onde"].startswith("source/creator/novo.d") for a in achados))

    def test_constante_http_reprova(self):
        d, raiz = self._arvore("", 'enum INC_INFO_DOCS_URI = "http://docs.inochi2d.com/";')
        with d:
            _, erros = m.varrer_fonte(raiz)
            self.assertTrue(any("INC_INFO_DOCS_URI" in e for e in erros))


if __name__ == "__main__":
    unittest.main()
