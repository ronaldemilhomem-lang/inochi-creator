"""P06: protótipo de ossos (FK, FABRIK, IK de dois ossos, CCD e limites).

As partes puras rodam sempre. O executável em D (tools/p06/) roda quando há `ldc2` no PATH, como
no passo P06 do CI.
"""
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p06_ossos as po  # noqa: E402

DEG = math.pi / 180


class PureTests(unittest.TestCase):
    def test_fk_of_a_bent_arm(self):
        skel = po.chain_skeleton([100, 80], [None, None], root=(10, 20))
        frames = po.fk(skel, [0.0, math.pi / 2])
        self.assertAlmostEqual(frames[1][0], 110)
        self.assertAlmostEqual(frames[1][1], 20)
        x, y = po.tip(skel, frames, [0, 1])
        self.assertAlmostEqual(x, 110)
        self.assertAlmostEqual(y, 100)

    def test_limit_excess_handles_ranges_that_cross_zero(self):
        skel = po.chain_skeleton([10, 10], [None, (-30, 30)])
        self.assertEqual(po.limit_excess(skel, [3.0, 0.0]), 0.0)
        self.assertAlmostEqual(po.limit_excess(skel, [0.0, 45 * DEG]) / DEG, 15)
        self.assertAlmostEqual(po.limit_excess(skel, [0.0, -170 * DEG]) / DEG, 140)

    def test_bent_start_stays_inside_limits(self):
        skel = po.chain_skeleton([10, 10, 10], [None, (0, 150), (-10, 5)])
        self.assertEqual([round(d / DEG, 9) for d in po.bent_start(skel)], [0, 15, 5])

    def test_grid_has_reachable_and_unreachable_targets(self):
        skel = po.SKELETONS["braco2"]
        dists = [math.hypot(x, y) for x, y in po.grid_targets(skel)]
        self.assertEqual(len(dists), 192)
        self.assertEqual(sum(d > po.reach(skel) for d in dists), 48)

    def test_evaluate_measures_gap_to_reference_and_jumps(self):
        skel = po.SKELETONS["braco2"]
        case = {"nome": "dois-ossos|0|grade|0|reta", "cadeia": [0, 1], "tolerancia": 0.01,
                "alvos": [[190.0, 0.0], [0.0, 400.0]]}
        frames = [{"desvios": [0.0, 0.0], "juntas": [[0, 0], [100, 0], [190, 0]], "iteracoes": 0, "ns": 5},
                  {"desvios": [math.pi / 2, 0.0], "juntas": [[0, 0], [0, 100], [0, 190]], "iteracoes": 0, "ns": 7}]
        row = po.evaluate("braco2", case, {"quadros": frames}, [0.0, 210.0])
        self.assertEqual(row["atingiu_referencia_tol"], 2)
        self.assertEqual(row["fora_do_alcance"], 1)
        self.assertAlmostEqual(row["erro_direcao_graus"][1], 0, places=9)
        self.assertAlmostEqual(row["alem_do_minimo_px"][1], 0, places=9)
        self.assertLess(row["fk_divergencia_px"], 1e-9)


@unittest.skipUnless(shutil.which("ldc2"), "ldc2 no PATH")
class PrototypeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = Path(tempfile.mkdtemp())
        cls.build = po.build(cls.temp / "p06_ossos")
        cls.exe = po.executable(cls.temp / "p06_ossos")

    def run_cases(self, skel, cases):
        source, target = self.temp / "in.json", self.temp / "out.json"
        source.write_text(json.dumps({"esqueleto": skel, "casos": cases}), encoding="utf-8")
        subprocess.run([str(self.exe), str(source), str(target)], check=True, timeout=120)
        return {c["nome"]: c for c in json.loads(target.read_text(encoding="utf-8"))["casos"]}

    def test_d_unittests_pass(self):
        self.assertTrue(self.build["unittest_ok"], self.build["unittest_saida"])
        self.assertTrue(self.build["executavel_ok"], self.build["executavel_erro"])

    def test_two_bone_ik_is_exact_and_matches_python_fk(self):
        skel = po.SKELETONS["braco2"]
        targets = [t for t in po.grid_targets(skel) if 15 < math.hypot(*t) <= po.reach(skel)]
        out = self.run_cases(skel, [{"nome": "a", "metodo": "dois-ossos", "cadeia": [0, 1], "alvos": targets}])
        for target, frame in zip(targets, out["a"]["quadros"]):
            x, y = po.tip(skel, po.fk(skel, frame["desvios"]), [0, 1])
            self.assertLess(math.hypot(x - target[0], y - target[1]), 1e-6)
            self.assertLess(math.hypot(x - frame["juntas"][-1][0], y - frame["juntas"][-1][1]), 1e-9)

    def test_limited_solvers_never_leave_the_limits(self):
        skel = po.SKELETONS["cauda6"]
        targets = po.grid_targets(skel)
        cases = [{"nome": m, "metodo": m, "cadeia": list(range(6)), "limites": True, "max_iter": 20, "alvos": targets}
                 for m in ("fabrik", "ccd")]
        out = self.run_cases(skel, cases)
        for m in ("fabrik", "ccd"):
            worst = max(po.limit_excess(skel, q["desvios"]) for q in out[m]["quadros"])
            self.assertLess(worst, 1e-9, m)

    def test_unreachable_target_straightens_the_chain_toward_it(self):
        skel = po.SKELETONS["braco3"]
        out = self.run_cases(skel, [{"nome": "f", "metodo": "fabrik", "cadeia": [0, 1, 2], "alvos": [[0.0, 500.0]]}])
        frame = out["f"]["quadros"][0]
        self.assertFalse(frame["alcancavel"])
        self.assertAlmostEqual(frame["desvios"][0], math.pi / 2, places=9)
        self.assertAlmostEqual(frame["distancia"], 500 - po.reach(skel), places=6)


if __name__ == "__main__":
    unittest.main()
