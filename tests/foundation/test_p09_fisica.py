"""P09: física.

As partes puras rodam sempre. O protótipo em D roda quando há `ldc2` no PATH, como no CI.
"""
import json
import math
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p09_fisica as pf  # noqa: E402


class PureTests(unittest.TestCase):
    def test_frame_times(self):
        self.assertEqual(len(pf.frame_times(60)), 361)
        self.assertEqual(pf.frame_times(15)[1], 1 / 15)
        var = pf.frame_times("variavel")
        steps = [b - a for a, b in zip(var, var[1:])]
        self.assertTrue(all(1 / 60 * 0.6 - 1e-12 <= s <= 1 / 60 * 1.4 + 1e-12 for s in steps))
        self.assertEqual(pf.frame_times("variavel"), var)  # semente fixa
        hitch = pf.frame_times("engasgo")
        steps = [b - a for a, b in zip(hitch, hitch[1:])]
        self.assertAlmostEqual(max(steps), 1.2)
        self.assertEqual(sum(1 for s in steps if s > 0.1), 2)

    def test_frames_are_float32_and_scenarios_move(self):
        for sc in pf.SCENARIOS:
            fr = pf.frames(sc, 60)
            self.assertTrue(all(pf.f32(x) == x and pf.f32(y) == y for _, x, y in fr))
        self.assertEqual({(x, y) for _, x, y in pf.frames("parado", 30)}, {(0.0, 0.0)})
        deg = pf.frames("degrau", 60)
        self.assertEqual(deg[29][1], 0.0)
        self.assertEqual(deg[30][1], 80.0)

    def test_angles_and_compare_wrap_around(self):
        fr = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)]
        ang = pf.angles([(0.0, 100.0), (100.0, 0.0)], fr, 100)
        self.assertAlmostEqual(ang[0][0], 0.0)
        self.assertAlmostEqual(ang[1][0], 90.0)
        self.assertAlmostEqual(ang[1][1], 1.0)
        # 179 e -179 graus distam 2 graus
        res = pf.compare(([0.0, 1.0], [179.0, 0.0], [1.0, 1.0]), ([0.0, 1.0], [-179.0, 0.0], [1.0, 1.0]))
        self.assertAlmostEqual(res["max_graus"], 2.0)
        self.assertTrue(pf.compare(([0.0], [float("nan")], [1.0]), ([0.0], [0.0], [1.0]))["nao_finito"])

    def test_compare_sdk_counts_bits(self):
        cases = [{"nome": "a"}, {"nome": "b"}]
        sdk = {"casos": [{"bits": [1, 2, 3, 4, 5, 6, 7, 8]}, {"bits": [1, 1, 1, 1]}]}
        rep = {"casos": [{"bits": [1, 2, 3, 4, 5, 9, 7, 8]}, {"bits": [1, 1, 1, 2]}]}
        out = pf.compare_sdk(cases, sdk, rep)
        self.assertEqual((out["quadros"], out["bob_iguais"], out["parametro_iguais"]), (3, 2, 2))
        self.assertEqual(out["exemplos_diferentes"][0]["quadro"], 1)

    def test_real_physics_reads_simplephysics_nodes(self):
        pup = {"physics": {"pixelsPerMeter": 500, "gravity": 9.8},
               "nodes": {"type": "Node", "name": "Root", "uuid": 1, "children": [
                   {"type": "Node", "name": "cabeca", "uuid": 2, "children": [
                       {"type": "SimplePhysics", "name": "franja", "uuid": 3, "model_type": "spring_pendulum",
                        "length": 80.0, "frequency": 2.5, "angle_damping": 0.3, "length_damping": 0.7, "children": []}]}]}}
        body = json.dumps(pup).encode()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "m.inx"
            path.write_bytes(b"TRNSRTS\0" + struct.pack(">I", len(body)) + body)
            out = pf.real_physics([path])
        self.assertEqual(list(out), ["m:franja#3"])
        cfg = out["m:franja#3"]
        self.assertTrue(cfg["mola"])
        self.assertEqual((cfg["comprimento"], cfg["frequencia"], cfg["pixels_por_metro"]), (80.0, 2.5, 500))

    def test_worst_and_checks(self):
        matrix = {"fps": {"fixo": {"p": {"balanco": {"15": {"max_graus": 0.1}, "60": {"max_graus": 0.05}},
                                         "degrau": {"15": {"max_graus": 3.0}}}}}}
        self.assertEqual(pf.worst(matrix, "fixo"), {"15": 3.0, "60": 0.05})
        self.assertEqual(pf.worst(matrix, "fixo", scenarios=("balanco",)), {"15": 0.1, "60": 0.05})

    def test_catalog(self):
        cat = json.loads(pf.CATALOG.read_text(encoding="utf-8"))
        self.assertEqual(set(cat["candidatos"]), {"box2d", "pbd"})
        for c in cat["candidatos"].values():
            self.assertEqual(len(c["commit"]), 40)
            self.assertTrue(all(len(h) == 64 for h in c["arquivos"].values()))
            self.assertTrue(all(any(f == s or f.startswith(s + "/") for s in c["sparse"]) for f in c["arquivos"]))


@unittest.skipUnless(shutil.which("ldc2"), "ldc2 no PATH")
class PrototypeTests(unittest.TestCase):
    def test_build_and_engines(self):
        with tempfile.TemporaryDirectory() as temp:
            built = pf.build_cli(Path(temp) / "p09_fisica")
            self.assertTrue(built["unittest_ok"], built["unittest_saida"])
            self.assertTrue(built["executavel_ok"], built["executavel_erro"])
            work = Path(temp)
            cmd = [str(built["exe"]), "trilha"]
            fr = pf.frames("balanco", 60)
            # o mesmo movimento a 30 e a 60 FPS: o passo fixo quase não muda; o original muda mais
            ref = {}
            for engine in ("original", "fixo"):
                for fps in (30, 60):
                    f = pf.frames("balanco", fps)
                    t, _ = pf.run_engine(cmd, engine, pf.CONFIGS["pendulo"], f, work)
                    ref[(engine, fps)] = (f, pf.angles(t, f, 100))
            def diff(engine):
                f30, a30 = ref[(engine, 30)]
                f60, a60 = ref[(engine, 60)]
                return max(abs(a30[i][0] - a60[2 * i][0]) for i in range(len(a30)))
            self.assertLess(diff("fixo"), 0.1)
            self.assertGreater(diff("original"), 0.2)
            # réplica: o formato do modo legado
            entrada = work / "e.json"
            entrada.write_text(json.dumps({"casos": [{"config": pf.CONFIGS["mola"], "quadros": [list(x) for x in fr[:10]]}]}))
            import subprocess
            subprocess.run([str(built["exe"]), "legado", str(entrada), str(work / "s.json")], check=True)
            out = json.loads((work / "s.json").read_text())
            self.assertEqual(len(out["casos"][0]["bits"]), 40)
            # energia: a mola do SDK sem amortecimento ganha energia; a corrigida não
            energia = pf.run_cli_json(built["exe"], "energia")["casos"]
            orig = [c for c in energia if c["tipo"] == "mola_original"]
            corr = [c for c in energia if c["tipo"] == "mola_corrigida"]
            self.assertTrue(all(c["relativa_20s"] > 1.1 for c in orig))
            self.assertTrue(all(abs(c["relativa_20s"] - 1) < 1e-3 for c in corr))
            self.assertTrue(math.isfinite(pf.run_cli_json(built["exe"], "custo")["casos"][0]["us_por_no_por_quadro"]))


if __name__ == "__main__":
    unittest.main()
