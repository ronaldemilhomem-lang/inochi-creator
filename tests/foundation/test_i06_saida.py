"""I06 (rascunho): saída Spout2, linhas, modo leve, falhas isoladas e engasgos."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import i06_saida as m  # noqa: E402


class Saida(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_tamanho_invalido(self):
        with self.assertRaises(ValueError):
            m.Saida().trocar_tamanho(0, 720)

    def test_modo_padrao_cpu(self):
        r = m.Saida().ligar()
        self.assertTrue(r["ok"])
        self.assertEqual(r["modo"], "cpu")

    def test_tres_linhas_mais_rapido(self):
        r = m.simular_linhas(m.PLANOS[2][1])
        self.assertTrue(all(v["qps"] >= 29.5 for v in r.values()))

    def test_engasgos_pioram_depois_de_15_min(self):
        e = m.engasgos(json.loads(m.DONO_P15.read_text(encoding="utf-8")))
        self.assertGreater(e["por_min_depois_15"], 3 * e["por_min_antes_15"])

    def test_gc_conferencia(self):
        linhas = [{"forma": "ponteiros", "heap_mb": k, "coleta_ms": k * 0.3} for k in (32, 128, 384)] + \
                 [{"forma": "sem_ponteiros", "heap_mb": k, "coleta_ms": 0.1} for k in (32, 128, 384)]
        self.assertEqual(m.conferir_gc(linhas), [])
        linhas[1]["coleta_ms"] = 1
        self.assertTrue(m.conferir_gc(linhas))


if __name__ == "__main__":
    unittest.main()
