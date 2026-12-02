"""Q08 recorded evidence: artifact integrity and preservation of Q02 case IDs."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "docs/evidencias/etapas/dados/q08"
LATER = {c["arquivo"]: c for c in json.loads((DATA / "fontes-posteriores.json").read_text(encoding="utf-8"))["alteracoes"]}


class MemoryEvidence(unittest.TestCase):
    def test_saved_raw_bytes_match_manifests_and_step_hashes(self):
        manifests = sorted(DATA.glob("*/manifest.json"))
        self.assertGreaterEqual(len(manifests), 4)
        for path in manifests:
            for name, expected in json.loads(path.read_text(encoding="utf-8")).items():
                file = path.parent / name
                self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), expected, str(file))
            report = json.loads((path.parent / "relatorio.json").read_text(encoding="utf-8"))
            for step in report.get("steps", {}).values():
                file = path.parent / step["log"]
                self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), step["log_sha256"], str(file))

    def test_linux_uses_same_case_ids_and_keeps_findings_visible(self):
        for folder in ("local-linux", "ci-linux-inicial"):
            report = json.loads((DATA / folder / "relatorio.json").read_text(encoding="utf-8"))
            self.assertEqual(len(report["baseline"]["casos"]), 77)
            self.assertEqual({case["id"] for case in report["baseline"]["casos"]}, set(report["instrumented_cases"]))
            self.assertFalse(report["memory_clean"])
            self.assertFalse(report["leak_absence_proven"])
            self.assertEqual({finding["finding"] for finding in report["findings"]}, {"Q02-GEO-QUAD", "Q02-SER-LIMITES"})
            for source, expected in report["source_sha256"].items():
                actual = hashlib.sha256((ROOT / source).read_bytes()).hexdigest()
                if actual == expected:
                    continue
                change = LATER.get(source)
                self.assertIsNotNone(change, f"{source} mudou depois da Q08 sem registro em fontes-posteriores.json")
                self.assertEqual((change["sha256_evidencia"], change["sha256_atual"]), (expected, actual), source)


if __name__ == "__main__":
    unittest.main()
