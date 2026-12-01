"""Quality catalog consistency: critical cases and targets (Q01)."""
import csv
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


class QualityCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads((ROOT / "docs/qualidade/casos-criticos.json").read_text(encoding="utf-8"))
        cls.targets = json.loads((ROOT / "docs/qualidade/metas.json").read_text(encoding="utf-8"))
        with (ROOT / "docs/dependencias.csv").open(encoding="utf-8") as stream:
            cls.steps = {row["etapa"] for row in csv.DictReader(stream)}
        cls.audit = {item["id"] for item in json.loads((ROOT / "docs/plano/auditoria.json").read_text(encoding="utf-8"))["items"]}

    def test_cases_reference_real_steps_audit_ids_and_gates(self):
        ids = [c["id"] for c in self.cases["casos"]]
        self.assertEqual(len(ids), len(set(ids)))
        for case in self.cases["casos"]:
            self.assertIn(case["gate"], self.cases["gates"], case["id"])
            self.assertTrue(set(case["etapas"]) <= self.steps, case["id"])
            self.assertTrue(set(case["auditoria"]) <= self.audit, case["id"])
            self.assertTrue(set(case["ambiente"]) <= set(self.cases["ambientes"]), case["id"])
            self.assertTrue(case["passos"] and case["criterio"], case["id"])
            for severity in case["severidade_se_falhar"].values():
                self.assertIn(severity, {"S1", "S2", "S3", "S4"}, case["id"])
            self.assertIn(case["status"], {"automatizado", "parcial", "definido"}, case["id"])

    def test_automation_and_evidence_point_to_existing_files(self):
        for case in self.cases["casos"]:
            for tool in re.findall(r"tools/[\w.]+", case.get("automacao", "")):
                self.assertTrue((ROOT / tool).is_file(), f"{case['id']}: {tool}")
            if "evidencia" in case:
                self.assertTrue((ROOT / case["evidencia"]).is_file(), case["id"])
            if case["status"] == "automatizado":
                self.assertIn("automacao", case, case["id"])

    def test_g0_covers_open_save_export_and_invalid_files(self):
        g0 = {c["id"] for c in self.cases["casos"] if c["gate"] == "G0"}
        self.assertTrue({"QC04", "QC05", "QC06", "QC07", "QC09"} <= g0)

    def test_targets_reference_audit_and_steps(self):
        ids = [m["id"] for m in self.targets["metas"]]
        self.assertEqual(len(ids), len(set(ids)))
        for target in self.targets["metas"]:
            self.assertTrue(set(target["auditoria"]) <= self.audit, target["id"])
            self.assertTrue(set(target["calibrar_em"]) <= self.steps, target["id"])
            self.assertIn(target["estado"], {"provisória", "decidida", "proposta"}, target["id"])


if __name__ == "__main__":
    unittest.main()


class AuditIndexTests(unittest.TestCase):
    def test_index_lists_every_audit_id_once(self):
        audit = [i["id"] for i in json.loads((ROOT / "docs/plano/auditoria.json").read_text(encoding="utf-8"))["items"]]
        rows = [line.split("|")[1].strip() for line in (ROOT / "tests/casos/auditoria/INDICE.md").read_text(encoding="utf-8").splitlines()
                if line.startswith("| ") and not line.startswith("| ID")]
        self.assertEqual(rows, audit)

    def test_index_coverage_column_matches_catalog(self):
        cases = json.loads((ROOT / "docs/qualidade/casos-criticos.json").read_text(encoding="utf-8"))["casos"]
        expected = {}
        for case in cases:
            for audit_id in case["auditoria"]:
                expected.setdefault(audit_id, set()).add(case["id"])
        text = (ROOT / "tests/casos/auditoria/INDICE.md").read_text(encoding="utf-8")
        covered = 0
        for line in text.splitlines():
            if line.startswith("| ") and not line.startswith("| ID"):
                cells = [c.strip() for c in line.split("|")]
                listed = set() if cells[4] == "—" else set(cells[4].split(", "))
                self.assertEqual(listed, expected.get(cells[1], set()), cells[1])
                covered += bool(listed)
        self.assertIn(f"Cobertos por caso crítico: {covered} de 89.", text)
