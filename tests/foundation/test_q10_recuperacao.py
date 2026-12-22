"""Q10: regras (lacunas citam o código; salvar por .swp + troca) e a classificação do projeto depois
de matar o editor. Matar e encher o disco ficam no passo do CI no Windows."""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import inx_inspect  # noqa: E402
import q10_recuperacao as q10  # noqa: E402


def inx(nos=1, extra=b"") -> bytes:
    puppet = {"meta": {"name": "t"}, "nodes": {"type": "Node", "name": "raiz", "uuid": 1,
                                               "children": [{"type": "Node", "name": f"n{i}", "uuid": i + 2}
                                                            for i in range(nos - 1)]}, "param": []}
    j = json.dumps(puppet).encode() + extra
    return inx_inspect.MAGIC + struct.pack(">I", len(j)) + j + inx_inspect.TEX_SECTION + struct.pack(">I", 0)


class Regras(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(q10.conferir(), [])

    def test_lacunas_altas(self):
        doc = json.loads(q10.LACUNAS.read_text(encoding="utf-8"))
        altas = {g["id"] for g in doc["lacunas"] if g["prioridade"] == "alta"}
        self.assertEqual(altas, set())
        self.assertEqual({g["id"] for g in doc["corrigidas"] if g["prioridade"] == "alta"},
                         {"autosave-pelo-nome", "autosave-apaga-antes-de-salvar", "restaurar-sem-copia-cai",
                          "swp-preso-depois-de-disco-cheio"})


class Classificar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.orig = self.d / "orig.inx"
        self.orig.write_bytes(inx(3))
        self.ref = q10.resumo(self.orig)
        self.p = self.d / "meu projeto.inx"

    def tearDown(self):
        self.tmp.cleanup()

    def c(self):
        return q10.classificar(self.p, q10.sha256(self.orig), self.ref)["estado"]

    def test_original_novo_estragado_sumiu(self):
        self.assertEqual(self.ref, {"nodes": 3, "parameters": 0, "textures": 0})
        self.p.write_bytes(self.orig.read_bytes())
        self.assertEqual(self.c(), "original")
        self.p.write_bytes(inx(3, extra=b" "))           # bytes diferentes, mesmo conteúdo
        self.assertEqual(self.c(), "novo")
        self.p.write_bytes(self.orig.read_bytes()[:40])  # cortado no meio
        self.assertEqual(self.c(), "estragado")
        self.p.write_bytes(b"\0" * len(self.orig.read_bytes()))  # tamanho certo, conteúdo zerado
        self.assertEqual(self.c(), "estragado")
        self.p.write_bytes(inx(2))                       # abre, mas perdeu um nó
        self.assertEqual(self.c(), "estragado")
        self.p.unlink()
        self.assertEqual(self.c(), "sumiu")


if __name__ == "__main__":
    unittest.main()
