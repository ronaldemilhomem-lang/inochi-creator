"""P07: sequenciador (linha do tempo).

As partes puras rodam sempre. O protótipo em D roda quando há `ldc2` no PATH, como no CI.
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p07_sequenciador as ps  # noqa: E402


class PureTests(unittest.TestCase):
    def test_duplicate_keys_finds_the_repeated_timestep(self):
        self.assertEqual(ps.duplicate_keys('{"timestep": 0.1, "a": {"b": 1, "b": 2}, "timestep": 0.1}'), ["b", "timestep"])
        self.assertEqual(ps.duplicate_keys('{"a": 1}'), [])

    def test_interaction_script_targets_frames_and_lanes(self):
        events = ps.interaction_events()
        self.assertEqual(sum(1 for e in events if e.get("botao")) > 0, True)
        self.assertEqual(events[-2], {"x": 300, "y": 13, "ctrl": True, "roda": 3})
        self.assertTrue(all("quadro" in e or "x" in e for e in events))

    def test_interaction_checks_on_expected_states(self):
        moved = [k * 10 for k in range(61)]
        lane = [0] + [k * 10 + 9 for k in range(1, 7)] + [k * 10 for k in range(7, 61)]
        state = {"acao": "sequenciador_estado", "selecionadas": 24, "tiques_por_pixel": 11_760_000 / 16 * 1.25 ** -3,
                 "quadros": [moved, moved] + [lane] * 4 + [moved, moved]}
        after_delete = [0] + [k * 10 for k in range(7, 61)]
        deleted = {"acao": "sequenciador_estado", "selecionadas": 0, "quadros": [moved, moved] + [after_delete] * 4}
        reopened = {"acao": "animacao_estado", "ok": True, "quadros": [moved, moved] + [after_delete] * 4}
        checks = ps.interaction_checks([state, deleted, reopened])
        self.assertEqual(set(checks), {"caixa_seleciona_24", "mover_e_colisao", "zoom_3_entalhes", "delete_apaga_24",
                                       "gravado_e_reaberto"})
        self.assertTrue(all(checks.values()), checks)
        state["selecionadas"] = 23
        self.assertFalse(ps.interaction_checks([state, deleted, reopened])["caixa_seleciona_24"])

    def test_summary_attributes_vertices_to_each_panel(self):
        steps = [{"indice": 1, "acao": "linha_do_tempo", "animacao": "ivt_p07_8_600", "ok": True},
                 {"indice": 2, "acao": "esperar"},
                 {"indice": 3, "acao": "medir", "vertices": [5000] * 3, "indices": [9000] * 3, "quadros_ms": [16, 17, 16]},
                 {"indice": 4, "acao": "sequenciador"}, {"indice": 5, "acao": "esperar"},
                 {"indice": 6, "acao": "medir", "vertices": [2500] * 3, "indices": [4000] * 3, "quadros_ms": [16, 16, 16]},
                 {"indice": 7, "acao": "sequenciador_estado", "primitivas": {"linhas": 74}},
                 {"indice": 8, "acao": "sequenciador"}, {"indice": 9, "acao": "esperar"},
                 {"indice": 10, "acao": "medir", "vertices": [2000] * 3, "indices": [3000] * 3, "quadros_ms": [15, 15, 15]}]
        out = ps.summary({"processo": {}, "passos": steps})
        row = out["linha_do_tempo"][0]
        self.assertEqual(row["vertices_do_painel"], {"original": 3000, "prototipo": 500})
        self.assertEqual(row["prototipo_primitivas"], {"linhas": 74})


@unittest.skipUnless(shutil.which("ldc2"), "ldc2 no PATH")
class PrototypeTests(unittest.TestCase):
    def test_d_unittests_and_measurement_scripts_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            report = ps.run_prototype(Path(temp) / "p07_seq")
        self.assertTrue(report["unittest_ok"], report["unittest_saida"])
        self.assertTrue(report["executavel_ok"], report["executavel_erro"])
        self.assertEqual(report["exit_code"], 0)
        self.assertTrue(all(c["ok"] for c in report["interacao"]))
        # 10 minutos em todas as taxas: ida e volta exata e nenhum quadro errado na reprodução
        for row in report["tempo"]:
            self.assertTrue(row["exata"], row)
            self.assertEqual(row["ida_volta_errada"], 0, row)
            self.assertTrue(all(r["quadros_errados"] == 0 for r in row["reproducao"]), row)
        # desenho limitado ao visível: no máximo uma linha de grade a cada 8 px de 1174 px
        self.assertTrue(all(d["linhas"] <= 1174 // 8 + 2 for d in report["desenho"]))


if __name__ == "__main__":
    unittest.main()
