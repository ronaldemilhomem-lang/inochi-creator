"""J03 (rascunho): exportar PSD (arte em camadas, sem rig)."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import j03_psd as m  # noqa: E402

NODE_MODULES = os.environ.get("NODE_PATH", "").split(os.pathsep)[0]
TEM_AG_PSD = bool(shutil.which("node") and NODE_MODULES and (Path(NODE_MODULES) / "ag-psd").is_dir())


class Regras(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_mesma_conta_do_sdk(self):
        # premultiplicado 100/128 -> 199 (100*255//128); volta: 199*128//255 = 99 (perde 1)
        px = bytes((100, 0, 64, 128, 0, 0, 0, 0, 200, 10, 0, 255))
        self.assertEqual(m.despremultiplicar(px), bytes((199, 0, 127, 128, 0, 0, 0, 0, 200, 10, 0, 255)))
        self.assertEqual(m.diferenca_volta(px, m.despremultiplicar(px))["maior"], 1)

    def test_ordem_nomes_e_ocultas(self):
        mod, tex = m.modelo_teste()
        cams, _ = m.camadas(mod, tex)
        nomes = [c["nome"] for c in cams]
        self.assertIn("Cabeça — 頭 🙂", nomes)
        self.assertIn("n" * 300, nomes)
        self.assertEqual(cams[0]["zsort"], 3)
        self.assertEqual(cams[-1]["zsort"], -5)
        self.assertTrue(any(c["oculta"] for c in cams))

    def test_documento_comeca_em_zero_e_recusa_grande(self):
        mod, tex = m.modelo_teste()
        doc = m.documento(m.camadas(mod, tex)[0])
        self.assertEqual(min(c["esquerda"] for c in doc["camadas"]), 0)
        self.assertEqual(min(c["topo"] for c in doc["camadas"]), 0)
        with self.assertRaises(m.Recusado):
            m.documento([])

    @unittest.skipUnless(TEM_AG_PSD, "sem node e ag-psd no NODE_PATH")
    def test_grava_e_le_de_volta(self):
        with tempfile.TemporaryDirectory() as d:
            r = m.conferir_real(Path(NODE_MODULES), Path(d), None, [])
            self.assertEqual(r["erros"], [])
            self.assertEqual(r["casos"]["teste"]["camadas"], 8)


if __name__ == "__main__":
    unittest.main()
