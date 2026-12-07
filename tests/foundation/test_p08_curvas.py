"""P08: curvas de animação.

As partes puras rodam sempre. O protótipo em D roda quando há `ldc2` no PATH, como no CI.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p08_curvas as pc  # noqa: E402


class PureTests(unittest.TestCase):
    def test_legacy_cases_cover_modes_tensions_and_snap(self):
        cases = pc.legacy_cases()
        self.assertEqual({c["modo"] for c in cases}, set(pc.MODES))
        self.assertEqual({c["snap"] for c in cases}, {False, True})
        tensions = {k[2] for c in cases if c["modo"] == "Bezier" for k in c["chaves"]}
        self.assertTrue({0.0, 0.5, 2.0, 4.5, 5.0, 10.0} <= tensions)
        # amostras e chaves já são float32 exatos (o editor lê float)
        for c in cases[:6]:
            self.assertTrue(all(pc.f32(a) == a for a in c["amostras"]))
            self.assertTrue(all(pc.f32(k[1]) == k[1] for k in c["chaves"]))
        self.assertEqual(pc.legacy_cases(), cases)  # semente fixa

    def test_compare_bits_counts_per_mode(self):
        cases = [{"modo": "Linear", "nome": "x", "snap": False, "amostras": [0.0, 1.0]},
                 {"modo": "Cubic", "nome": "y", "snap": True, "amostras": [2.0]}]
        sdk = {"casos": [{"bits": [1, 2]}, {"bits": [3]}]}
        rep = {"casos": [{"bits": [1, 5]}, {"bits": [3]}]}
        out = pc.compare_bits(cases, sdk, rep)
        self.assertEqual((out["amostras"], out["iguais"]), (3, 2))
        self.assertEqual(out["por_modo"]["Linear"], {"amostras": 2, "iguais": 1})
        self.assertEqual(out["exemplos_diferentes"][0]["quadro"], 1.0)

    def test_edit_script_has_one_state_per_check(self):
        steps = pc.edit_steps()
        states = [s for s in steps if s["acao"] == "curvas_estado"]
        self.assertEqual(len(states), 18)
        events = [e for s in steps if s["acao"] == "curvas_entrada" for e in s["eventos"]]
        self.assertTrue(any(e.get("ancora") for e in events))
        self.assertTrue(all(any(k in e for k in ("chave", "alca", "q", "x", "ancora", "desfazer", "refazer", "interp",
                                                  "modo", "apagar")) for e in events))

    def test_edit_checks_on_synthetic_states(self):
        def key(q, v, interp="bezier", modo="limitado", sel=False, e=(-1.0, 0.0), s=(1.0, 0.0)):
            return {"q": q, "v": v, "interp": interp, "modo": modo, "sel": sel, "entrada": list(e), "saida": list(s)}

        def state(sel=0, curvas=None, vista=None, desfazer=2):
            curvas = curvas or [{"total": 13, "chaves": [key(i * 10, 0.0) for i in range(13)]} for _ in range(4)]
            return {"selecionadas": sel, "curvas": curvas, "vista": vista or {"tpp": 1.0, "vpp": 1.0}, "desfazer": desfazer}

        import copy
        base = state()
        s = [copy.deepcopy(base) for _ in range(18)]
        s[1]["selecionadas"], s[2]["selecionadas"], s[4]["selecionadas"] = 20, 24, 1
        s[4]["curvas"][0]["chaves"][4]["sel"] = True
        s[5]["curvas"][0]["chaves"][4].update(q=43.0, v=0.2)
        s[6]["curvas"][0]["chaves"][4].update(q=49.0)
        s[8]["curvas"][1]["chaves"][6].update(modo="alinhado", entrada=[-2.0, -1.0], saida=[2.0, 1.0])
        s[9]["curvas"][1]["chaves"][6]["interp"] = "constante"
        s[11]["selecionadas"] = 12
        for i in (12, 14):
            s[i]["curvas"][0]["total"] = 13 - 12
        s[15]["vista"] = {"tpp": 1.0, "vpp": 1.25 ** -3}
        s[16]["vista"] = {"tpp": 1.25 ** -2, "vpp": 1.25 ** -3}
        checks = pc.edit_checks(s)
        self.assertTrue(all(checks.values()), checks)
        s[6]["curvas"][0]["chaves"][4]["q"] = 51.0
        self.assertFalse(pc.edit_checks(s)["colisao_para_no_49"])

    def test_measures_label_panels_in_script_order(self):
        steps = [{"acao": "curvas_animacao", "animacao": "a"}]
        for ms in (100, 5, 4):
            steps.append({"acao": "medir", "quadros_ms": [ms], "vertices": [ms * 10], "indices": [ms * 20]})
        out = pc.measures(steps)
        self.assertEqual([m["painel"] for m in out], ["timeline", "curvas", "nenhum"])
        self.assertEqual(out[0]["vertices_mediana"], 1000)

    def test_catalog_pins_compatible_and_incompatible_commits(self):
        cat = json.loads(pc.CATALOG.read_text(encoding="utf-8"))
        cands = cat["candidatos"]
        self.assertEqual({c["esperado"] for c in cands.values()}, {"compila", "falha"})
        for c in cands.values():
            self.assertEqual(len(c["commit"]), 40)
            self.assertTrue(all(len(h) == 64 for h in c["arquivos"].values()))
            self.assertEqual(c["licenca"], "MIT")
        self.assertTrue(pc.imgui_ok({"imgui_licenca_ok": True, "candidatos": {
            "a": {"esperado": "compila", "sha256_ok": True, "compilou": True, "resultado": {"casos": [{"ok": True}]}},
            "b": {"esperado": "falha", "sha256_ok": True, "compilou": False}}})[0])


@unittest.skipUnless(shutil.which("ldc2"), "ldc2 no PATH")
class PrototypeTests(unittest.TestCase):
    def test_d_unittests_and_measurements(self):
        with tempfile.TemporaryDirectory() as temp:
            report = pc.run_prototype(Path(temp) / "p08_curvas")
        self.assertTrue(report["unittest_ok"], report["unittest_saida"])
        self.assertTrue(report["executavel_ok"], report["executavel_erro"])
        ok, checks = pc.prototype_ok(report)
        self.assertTrue(ok, checks)
        # limiares do Bezier original: monótono até τ = 1,5; satura acima de 4,5
        self.assertAlmostEqual(report["analise"]["bezier_limiar_monotonia"], 1.5, places=6)
        self.assertAlmostEqual(report["analise"]["bezier_limiar_saturacao"], 4.5, places=6)
        # Bézier no tempo: erro abaixo de um tique
        self.assertLess(report["modelo"]["bezier_no_tempo"]["erro_max_tempo_tiques"], 1)
        # desenho: nunca mais de uma coluna de pixel por curva de traço denso
        for row in report["desenho"]["cenarios"]:
            if "linhas" in row:
                self.assertLessEqual(row["linhas"] + row.get("retangulos", 0), row["curvas"] * (1174 * 2 + 16) + 200)


if __name__ == "__main__":
    unittest.main()
