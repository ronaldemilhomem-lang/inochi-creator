"""B05 (rascunho): a lista de lacunas de desfazer acompanha o código."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as m  # noqa: E402


def doc():
    return json.loads(m.LACUNAS.read_text(encoding="utf-8"))


class Lacunas(unittest.TestCase):
    def test_real_ok(self):
        self.assertEqual(m.conferir(doc()), [])

    def test_trecho_que_sumiu_reprova(self):
        d = doc(); d["lacunas"][0]["trecho"] = "isto não existe no código"
        self.assertTrue(any("não está mais" in e for e in m.conferir(d)))

    def test_limite_mudou_reprova(self):
        d = doc(); d["limite_atual"]["trecho"] = "maxUndoBytes"
        self.assertTrue(any("limite_atual" in e for e in m.conferir(d)))


class LacunasB06(unittest.TestCase):
    def test_b06_real_ok_e_sem_limite(self):
        d = json.loads((ROOT / "docs/b06/lacunas.json").read_text(encoding="utf-8"))
        self.assertNotIn("limite_atual", d)
        self.assertEqual(m.conferir(d), [])
        self.assertEqual(m.main([]), 0)


if __name__ == "__main__":
    unittest.main()
