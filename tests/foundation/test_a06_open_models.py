"""A06/QC04: pure parts of tools/a06_open_models.py (the editor run itself is Windows-only)."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import a06_open_models as a06  # noqa: E402


def run(state="opened", seconds=1.0, peak=300.0, dumps=()):
    return {"state": state, "seconds_to_title": seconds if state == "opened" else None,
            "peak_working_set_mib": peak, "private_mib": peak / 2, "crashdumps": list(dumps)}


class OpenModelsTests(unittest.TestCase):
    def test_nearest_rank_percentiles(self):
        values = [5.0, 1.0, 4.0, 2.0, 3.0]
        self.assertEqual(a06.nearest_rank(values, 50), 3.0)
        self.assertEqual(a06.nearest_rank(values, 95), 5.0)
        self.assertEqual(a06.nearest_rank([7.0], 95), 7.0)
        self.assertIsNone(a06.nearest_rank([], 50))
        self.assertEqual(a06.nearest_rank(list(range(1, 101)), 95), 95)

    def test_expected_title_uses_file_name(self):
        self.assertEqual(a06.expected_titles(Path("C:/x/Aka.inx")), ("InochiVTuber - Aka.inx", "Inochi Creator - Aka.inx"))

    def test_fixture_passes_only_with_all_opens_and_no_crash_dump(self):
        ok = a06.fixture_result("Aka.inx", [run(seconds=s) for s in (3, 1, 2, 5, 4)], 5)
        self.assertTrue(ok["aprovado"])
        self.assertEqual((ok["tempo_ate_janela_s"]["p50"], ok["tempo_ate_janela_s"]["p95"]), (3, 5))
        one_timeout = a06.fixture_result("Aka.inx", [run()] * 4 + [run(state="timeout")], 5)
        self.assertFalse(one_timeout["aprovado"])
        self.assertEqual(one_timeout["abertas"], 4)
        dump = a06.fixture_result("Aka.inx", [run()] * 4 + [run(dumps=["inochi-creator-crashdump.txt"])], 5)
        self.assertFalse(dump["aprovado"])

    def test_report_fails_when_an_original_changes(self):
        fixture = a06.fixture_result("Aka.inx", [run()] * 5, 5)
        good = a06.build_report([fixture], {"Aka.inx": ("a", "a")}, {}, 5, 5)
        self.assertEqual((good["result"], good["originals_preserved"]), ("aprovado", True))
        self.assertIn("Inconclusivo para calibração", good["calibracao"])
        bad = a06.build_report([fixture], {"Aka.inx": ("a", "b")}, {}, 5, 5)
        self.assertEqual(bad["result"], "reprovado")
        self.assertIn("Aka.inx: original alterado", bad["failures"])

    def test_refuses_outside_windows(self):
        if sys.platform == "win32":
            self.skipTest("Windows executa de verdade")
        self.assertEqual(a06.main(["--out-dir", ".", "--fixture", "x.inx", "--output", "r.json"]), 2)


if __name__ == "__main__":
    unittest.main()
