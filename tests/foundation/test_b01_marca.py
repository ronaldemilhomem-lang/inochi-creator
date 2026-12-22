"""B01: a identidade própria substitui cada ativo bloqueado com o mesmo tamanho e é reproduzível."""
from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

try:
    import PIL
    import b01_marca as m
except ImportError:  # Pillow é opcional nos testes da fundação
    PIL = None


@unittest.skipIf(PIL is None, "sem Pillow")
class Marca(unittest.TestCase):
    def test_cobre_todos_os_ativos_bloqueados(self):
        inv = json.loads((ROOT / "docs/licencas/inventario.json").read_text(encoding="utf-8"))
        bloqueados = {a["caminho"] for c in inv["componentes"] if c["licenca_concluida"] == "LicenseRef-Inochi2D-Branding"
                      for a in c["arquivos"] if a["caminho"].endswith(".png")}
        substitui = {v[1] for v in m.ARQUIVOS.values()}
        self.assertTrue(bloqueados)
        self.assertEqual(bloqueados - substitui, set())

    def test_editor_usa_a_marca_nova(self):
        fontes = "".join(p.read_text(encoding="utf-8", errors="replace") for p in (ROOT / "source").rglob("*.d"))
        for nome in m.ARQUIVOS:
            if nome != "logo_256.png":   # o upstream também não embute o de 256
                self.assertIn(f'import("marca/{nome}")', fontes)
        rc = (ROOT / "build-aux/windows/inochi-creator.rc").read_text(encoding="utf-8")
        self.assertIn("res/marca/inochivtuber.ico", rc)
        config = (ROOT / "source/creator/config.d").read_text(encoding="utf-8")
        self.assertIn(f'INC_APP_NAME = "{m.NOME}"', config)

    @unittest.skipUnless(getattr(PIL, "__version__", "") == "13.0.0", "hashes fixados com Pillow 13.0.0")
    def test_reproduzivel_e_mesmo_tamanho(self):
        self.assertEqual(m.main(["verificar"]), 0)


if __name__ == "__main__":
    unittest.main()
