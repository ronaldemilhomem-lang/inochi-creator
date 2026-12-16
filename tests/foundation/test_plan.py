"""Exercise rejection paths that could otherwise approve an invalid plan."""
import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_plan import PlanError, validate, validate_source_map


class PlanValidationTests(unittest.TestCase):
    def setUp(self):
        with (ROOT / "docs/dependencias.csv").open(encoding="utf-8", newline="") as stream:
            self.steps = list(csv.DictReader(stream))
        self.audit = json.loads((ROOT / "docs/plano/auditoria.json").read_text(encoding="utf-8"))["items"]

    def step(self, key):
        return next(row for row in self.steps if row["etapa"] == key)

    def rejects(self, text):
        with self.assertRaisesRegex(PlanError, text):
            validate(self.steps, self.audit, ROOT)

    def test_actual_plan_has_100_steps_89_requirements_and_no_cycles(self):
        result = validate(self.steps, self.audit, ROOT)
        self.assertEqual((result["etapas"], result["pendencias"]), (100, 89))
        # Q01 concluída em 02/12/2026 e A06 em 03/12/2026: os protótipos P05 a P19 e a Q04 ficam
        # liberados. A P04 foi concluída em 04/12/2026, a P05 e a P06 em 06/12/2026, a P07 e a
        # P08 em 07/12/2026, a P09, a P10 e a P11 em 08/12/2026, a P12 e a P13 em 13/12/2026, a P14
        # em 14/12/2026; elas saem da lista. A P11 libera a P12 e a P13; as outras não liberam etapa
        # nova (a G03 também depende da G02, a F01 da D06, a E01 da B04, a I01 da H01, a I02 da I01
        # e da D06, e a I04 da I02). A Q04 e a Q05 foram concluídas em 15/12/2026 e a P15 em 16/12/2026.
        for stage in ("P19", "Q03"):
            self.assertIn(stage, result["liberadas"])
        for stage in ("Q01", "A06", "P04", "P05", "P06", "P07", "P08", "P09", "P10", "P11", "P12", "P13", "P14", "P15", "Q04", "Q05", "G03", "F01",
                      "E01", "I01", "I02", "I04"):
            self.assertNotIn(stage, result["liberadas"])

    def test_rejects_missing_roadmap_step(self):
        self.steps.pop()
        self.rejects("IDs divergentes em etapas")

    def test_rejects_duplicate_audit_id(self):
        self.audit.append(copy.deepcopy(self.audit[0]))
        self.rejects("IDs duplicados em auditoria")

    def test_rejects_unknown_dependency(self):
        self.step("A02")["depende_de"] = "A99"
        self.rejects("Dependência desconhecida")

    def test_rejects_dependency_cycle(self):
        self.step("A01")["depende_de"] = "A02"
        self.rejects("Ciclo")

    def test_rejects_premature_start(self):
        self.step("D06")["status"] = "em_andamento"
        self.rejects("iniciou antes")

    def test_rejects_completion_without_evidence(self):
        self.step("A02")["status"] = "concluido"
        self.step("A02")["evidencia"] = ""
        self.rejects("Conclusão sem evidência")

    def test_rejects_cross_namespace_evidence(self):
        self.step("A01")["evidencia"] = "docs/evidencias/auditoria/A01.md"
        self.rejects("fora do namespace etapas")

    def test_rejects_traversal_in_evidence(self):
        self.step("A01")["evidencia"] = "docs/evidencias/etapas/../../README.md"
        self.rejects("Caminho inválido")

    def test_policy_decided_does_not_approve_execution(self):
        decided = next(row for row in self.audit if row["policy"] == "Decidido")
        self.assertEqual(decided["execution_status"], "pendente")
        decided["execution_status"] = "concluido"
        self.rejects("Evidência ausente|fora do namespace")

    def test_catches_missing_source_in_map(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            (root / "docs/mapa-codigo.csv").write_text(
                "arquivo,simbolo,linha,sha256\nmissing.d,main,1,invalid\n", encoding="utf-8")
            with self.assertRaisesRegex(PlanError, "Arquivo inválido"):
                validate_source_map(root)


if __name__ == "__main__":
    unittest.main()
