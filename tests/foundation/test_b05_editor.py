"""B05: modelo de teste e comparação de projetos do teste de desfazer (sem abrir o editor)."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import b05_editor as m  # noqa: E402


class Fixtures(unittest.TestCase):
    def test_sempre_iguais(self):
        with tempfile.TemporaryDirectory() as td:
            a, b = Path(td) / "a", Path(td) / "b"
            for p in (a, b):
                p.mkdir()
                m.gerar(p)
            nomes = sorted(x.name for x in a.iterdir())
            self.assertEqual(nomes, ["camadas.kra", "camadas.psd", "modelo.inx", "troca.tga"])
            for n in nomes:
                self.assertEqual((a / n).read_bytes(), (b / n).read_bytes(), n)


class Comparar(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        m.gerar(self.dir)
        self.modelo = self.dir / "modelo.inx"

    def outro(self, dados: bytes) -> Path:
        p = self.dir / "outro.inx"
        p.write_bytes(dados)
        return p

    def test_igual(self):
        self.assertEqual(m.comparar(self.modelo, self.modelo), [])

    def test_nome_trocado_aparece(self):
        r = m.comparar(self.modelo, self.outro(self.modelo.read_bytes().replace(b'"Rosto"', b'"Rosta"', 1)))
        self.assertEqual(len(r), 1)
        self.assertTrue(r[0].endswith(".name"), r)

    def test_pixel_trocado_aparece(self):
        d = bytearray(self.modelo.read_bytes())
        d[-100] ^= 1
        self.assertEqual(m.comparar(self.modelo, self.outro(bytes(d))), ["texturas"])

    def test_arquivo_errado_reprova(self):
        with self.assertRaises(ValueError):
            m.ler(self.outro(b"X" + self.modelo.read_bytes()[1:]))


class Mascaras(unittest.TestCase):
    def test_nome_do_no_ou_nada(self):
        with tempfile.TemporaryDirectory() as td:
            m.gerar(Path(td))
            boneco, _ = m.ler(Path(td) / "modelo.inx")
        self.assertEqual(m.mascaras(boneco), [("Olho", "Rosto", "Mask"), ("Composto", "Cabelo", "DodgeMask")])
        boneco["nodes"]["children"][0]["children"][0]["uuid"] = 999  # Rosto com ID novo, máscara com o antigo
        self.assertEqual(m.mascaras(boneco)[0], ("Olho", None, "Mask"))


if __name__ == "__main__":
    unittest.main()
