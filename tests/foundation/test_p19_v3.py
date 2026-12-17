"""Regressions from the P19 v2 owner report; no camera or Windows required."""
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p19"))
import analise
import amostrador
import rastreio
import p19_bench_dono as bench


class P19V3(unittest.TestCase):
    def test_fps_higher_is_better(self):
        s = [{"editor": {"fps": f}, "rastreio": {"fps": f}} for f in (23.6, 34.7, 44.1)]
        for k in ("editor_fps", "rastreio_fps"):
            r = analise.combinar(s)[k]
            self.assertEqual((r["pior"], r["mediana"], r["melhor"]), (23.6, 34.7, 44.1))

    def test_partial_never_approves(self):
        r = analise.sessao({}, [], {"fps": 31, "parcial": True, "ms_captura_ate_resultado": {"p95": 20}})
        self.assertIsNone(r["rastreio"]["fps"])
        self.assertEqual(r["rastreio"]["checkpoint"]["fps"], 31)
        self.assertEqual(analise.metas([r], True)["M01_fps_rastreio"]["resultado"], "inconclusiva")

    def test_memory_missing(self):
        good = {"processos": {"editor": {"minutos": 10, "crescimento_privada_mb_h": 12}}}
        self.assertEqual(analise.metas([good, {}], True)["M03_crescimento_mb_h"]["resultado"], "inconclusiva")

    def test_memory_series(self):
        samples = [{"t": i, "editor": {"cpu": 20, "ws_mb": 1000, "privada_mb": 900 + i/10}} for i in range(600)]
        r = analise.processo(samples, "editor")
        self.assertAlmostEqual(r["crescimento_privada_mb_h"], 360)
        self.assertEqual(r["memoria_privada_variacao_mb"], 59.9)
        self.assertEqual(r["amostras"], 600)

    def test_gpu_engines_not_added(self):
        inst = {"pid_1_luid_X_phys_0_eng_0_engtype_3D": 40,
                "pid_2_luid_X_phys_0_eng_0_engtype_3D": 20,
                "pid_1_luid_X_phys_0_eng_1_engtype_3D": 50}
        r = amostrador.gpu_por_pid(inst, {"editor": 1}, "engtype_3D")
        self.assertEqual(r["_pc"], 60)
        self.assertEqual(r["editor"], 50)

    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"r.json"
            rastreio.gravar_json(p, {"parcial": True, "quadros": 10})
            rastreio.gravar_json(p, {"parcial": False, "quadros": 20})
            self.assertEqual(json.loads(p.read_text())["quadros"], 20)
            self.assertFalse(p.with_suffix(".json.tmp").exists())

    def test_preflight_fail_closed(self):
        self.assertIn("FPS e latência do rastreamento", bench.verificar_previa({}))
        s = {"rastreio": {"fps": 15, "ms_captura_ate_resultado": {"p95": 75}},
             "editor": {"fps": 23, "falhas_envio": 0}, "editor_rc": 0, "rastreio_rc": 0,
             "amostrador_rc": 0, "amostras": 25, "cpu_pc_pct": {"p95": 95},
             "processos": {"editor": {"cpu": 10}, "rastreio": {"cpu": 10}},
             "gpu_contadores": True, "gpu3d_pc_pct": {"p95": 98},
             "receptor": {"quadros_novos": 40}}
        self.assertEqual(bench.verificar_previa(s), [])
        s["rastreio_rc"] = 1
        self.assertTrue(bench.verificar_previa(s))

    def test_stderr_flood_does_not_block_worker(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            script = root / "tools" / "p19" / "rastreio.py"
            script.parent.mkdir(parents=True)
            script.write_text("import sys, pathlib, json\n"
                              "sys.stderr.write('x' * 1000000)\n"
                              "pathlib.Path(sys.argv[sys.argv.index('--saida')+1]).write_text(json.dumps({'fps': 15}))\n",
                              encoding="utf-8")
            with patch.object(bench, "HERE", root), (root/"stderr").open("w") as log:
                p = bench.iniciar_rastreio(Path(sys.executable), root, "sintetica", 3, 20, root, log)
                try:
                    self.assertEqual(p.wait(timeout=10), 0)
                finally:
                    bench.parar_processo(p)
            self.assertEqual((root/"stderr").stat().st_size, 1000000)
            self.assertEqual(bench.ler_json(root/"rastreio.json")["fps"], 15)

    def test_watchdog_startup_and_stall(self):
        self.assertFalse(bench.sem_progresso(59, 0, None))
        self.assertTrue(bench.sem_progresso(61, 0, None))
        self.assertFalse(bench.sem_progresso(30, 10, 123))
        self.assertTrue(bench.sem_progresso(36, 10, 123))

    def test_cpu_transport_recipe_unchanged(self):
        steps = bench.roteiro(Path("model.inx"), Path("ivt_spout.dll"), 10, 25)
        spout = next(p for p in steps if p["acao"] == "spout")
        self.assertEqual((spout["nome"], spout["largura"], spout["altura"]), ("InochiVTuber", 1280, 720))


if __name__ == "__main__":
    unittest.main()
