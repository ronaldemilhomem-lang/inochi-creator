"""B01 (rascunho): a identidade própria substitui cada ativo bloqueado com o mesmo tamanho e é reproduzível."""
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
        bloqueados = {a["caminho"] for c in inv["componentes"] if c.get("distribuido") == "bloqueado"
                      for a in c["arquivos"] if a["caminho"].endswith(".png")}
        substitui = {v[1] for v in m.ARQUIVOS.values()}
        self.assertEqual(bloqueados - substitui, set())

    @unittest.skipUnless(getattr(PIL, "__version__", "") == "13.0.0", "hashes fixados com Pillow 13.0.0")
    def test_reproduzivel_e_mesmo_tamanho(self):
        self.assertEqual(m.main(["verificar"]), 0)


if __name__ == "__main__":
    unittest.main()
