"""P13: filtros — métricas com respostas conhecidas, montagem da série, escolha e (com ldc2 e
inmath disponíveis no CI) os unittests do D. Precisa de numpy para as métricas."""
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

try:
    import numpy as np
    TEM_NUMPY = True
except ImportError:
    TEM_NUMPY = False

import p13_filtros as pf  # noqa: E402


class SerieTests(unittest.TestCase):
    def test_segments_and_ground_truth(self):
        lim = pf.limites()
        self.assertEqual(lim["parado"], (0, 90))
        self.assertEqual(lim["parado_virado"][1], sum(n for _, n in pf.SEGMENTOS))
        gt = pf.gt_serie()
        self.assertEqual(len(gt), 606)
        a, b = lim["giro_lento"]
        self.assertAlmostEqual(max(g[0] for g in gt[a:b]), 35.0, places=1)
        a, b = lim["viradas"]
        self.assertEqual(gt[a + 30], (30.0, 0.0, 0.0))
        self.assertEqual(gt[a + 100], (0.0, 20.0, 0.0))
        self.assertEqual(gt[a + 22][0], 15.0)   # meio da rampa
        seq = pf.sequencia()
        self.assertEqual(len(seq["quadros"]), 606)
        fortes = [i for i, q in enumerate(seq["quadros"]) if q["degr"] == "ruido_forte"]
        self.assertEqual((fortes[0], fortes[-1]), (90, 179))
        self.assertEqual(len({q["semente"] for q in seq["quadros"]}), 606)

    def test_filter_grid(self):
        g = pf.grade(-45, 45)
        ids = [f["id"] for f in g]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("nenhum", ids)
        self.assertEqual(sum(1 for f in g if f["tipo"] == "um_euro"), 36)
        self.assertEqual({f["nivel"] for f in g if f["tipo"] == "original"}, {1, 5, 10})

    def test_catalog(self):
        cat = json.loads(pf.CATALOG.read_text(encoding="utf-8"))["fontes"]
        self.assertEqual(cat["inmath"]["commit"], "c126d978e2034675dbd58eb110e735ba91b805ab")
        for c in cat.values():
            self.assertEqual(len(c["commit"]), 40)
            pats = [p.strip("/") for p in c["sparse"]]
            self.assertTrue(all(any(f == p or f.startswith(p + "/") for p in pats) for f in c["arquivos"]))


@unittest.skipUnless(TEM_NUMPY, "numpy")
class MetricTests(unittest.TestCase):
    def test_lag(self):
        t = np.arange(60) / 30
        ref = 15 * np.sin(2 * np.pi * 2 * t)
        self.assertAlmostEqual(pf.atraso_ms(list(ref), list(ref), 0, 60), 0.0)
        atrasado = np.r_[np.zeros(2), ref[:-2]]
        self.assertAlmostEqual(pf.atraso_ms(list(ref), list(atrasado), 0, 60), 66.67, delta=2)
        # meio período depois com o sinal trocado não é atraso
        self.assertLess(pf.atraso_ms(list(ref), list(0.5 * ref), 0, 60), 1.0)

    def test_jitter_amplitude_step(self):
        v = [1.0] * 15 + [0.0, 2.0] * 20
        self.assertAlmostEqual(pf.tremor(v, 0, len(v)), 1.0)
        ref = list(np.sin(np.arange(60) / 3))
        self.assertAlmostEqual(pf.amplitude(ref, [0.5 * x for x in ref], 0, 60), 0.5)
        y = [0, 0, 5, 9.5, 10.4, 10, 10]
        t90, ultra = pf.degrau(y, 0, 7, 0.0, 10.0)
        self.assertAlmostEqual(t90, 3 * 1000 / 30)
        self.assertAlmostEqual(ultra, 4.0, places=6)

    def test_blinks(self):
        t, g, x = pf.piscadas(30, 0.0)
        self.assertAlmostEqual(g.max(), 1.0)
        m = pf.avaliar_piscadas(t, g, list(g))
        self.assertAlmostEqual(m["pico_retido"], 1.0)
        self.assertEqual(m["tremor_aberto"], 0.0)

    def test_choice(self):
        def m(tre, atraso, amp=1.0, ultra=0.0):
            return {"tremor_ruido_forte": [tre] * 3, "atraso_aceno_ms": atraso, "amplitude_aceno": amp,
                    "degrau_t90_ms": [100.0] * 4, "degrau_ultrapassa_pct": [ultra] * 4}
        av = {"nenhum": m(1.0, 0.0), "mmea_100": m(0.3, 60.0), "mmea_33": m(0.6, 20.0),
              "um_euro_1.0_0.1": m(0.2, 30.0), "um_euro_0.5_0.0": m(0.1, 30.0, amp=0.8), "kalman_10": m(0.1, 10.0, ultra=12.0)}
        e = pf.escolher(av)["familias"]
        self.assertEqual(e["mmea"]["melhor"]["filtro"], "mmea_33")
        self.assertEqual(e["um_euro"]["melhor"]["filtro"], "um_euro_1.0_0.1")
        self.assertIsNone(e["kalman"]["melhor"])


if __name__ == "__main__":
    unittest.main()
