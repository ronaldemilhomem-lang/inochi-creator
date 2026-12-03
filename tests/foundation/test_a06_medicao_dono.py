"""A06: pasta de medição para o PC do dono (tools/a06_medicao_dono.py, vira medir.py no pacote)."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import a06_medicao_dono as medicao  # noqa: E402


class MeasurementTests(unittest.TestCase):
    def test_official_model_with_wrong_hash_is_not_used(self):
        temp = Path(tempfile.mkdtemp())
        fake = temp / "Aka.inx"
        fake.write_bytes(b"TRNSRTS\x00 not the real model")
        midori = temp / "Midori.inx"
        midori.write_bytes(b"x")
        found, notes = medicao.fetch_models(temp / "baixados", [fake, midori])
        self.assertEqual(found, [])
        self.assertEqual(sorted(n.split(":")[0] for n in notes), ["Aka.inx", "Midori.inx"])
        self.assertTrue(all("SHA-256 diferente" in n for n in notes))

    def test_summary_has_no_paths(self):
        qc04 = {"result": "aprovado", "originals_preserved": True, "fixtures": [{
            "fixture": "Aka.inx", "abertas": 5, "repeticoes": 5,
            "tempo_ate_janela_s": {"p50": 1.2, "p95": 1.8}, "pico_working_set_mib": {"max": 610.0},
            "execucoes": [{"seconds_to_title": 1.2, "crashdumps": []}] * 5}]}
        qc05 = {"qc05_aprovado": True, "qc05": [{
            "fixture": "Aka.inx", "aprovado": True, "failures": [], "salvo_1_igual_salvo_2_em_bytes": True,
            "m13": {"pixels_dentro_4": 1.0, "ssim_blocos_8": 1.0, "identico": True, "largura": 900},
            "processo_1": {"passos": [{"arquivo": "C:\\Users\\alguem\\AppData\\Local\\Temp\\x.inx"}]}}]}
        summary = medicao.summarize(qc04, qc05)
        text = json.dumps(summary)
        self.assertNotIn("Users", text)
        self.assertEqual(summary["qc04"]["modelos"]["Aka.inx"]["abertas"], "5/5")
        self.assertEqual(summary["qc05"]["modelos"]["Aka.inx"]["m13"]["identico"], True)

    def test_refuses_outside_windows(self):
        if sys.platform == "win32":
            self.skipTest("Windows executa de verdade")
        self.assertEqual(medicao.main(["--sem-pausa"]), 2)

    def test_pinned_hashes_match_the_fixture_record(self):
        record = json.loads((ROOT / "docs/evidencias/etapas/dados/q01/fixtures-verify.json").read_text(encoding="utf-8"))
        pinned = {f["file"]: (f["expected_sha256"], f["expected_bytes"]) for f in record["files"]}
        for name, value in medicao.MODELS.items():
            self.assertEqual(pinned[name], value)
        self.assertEqual(record["commit"], medicao.MODELS_COMMIT)


if __name__ == "__main__":
    unittest.main()
