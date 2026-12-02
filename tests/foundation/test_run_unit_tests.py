"""Q02: orquestrador da suíte unitária (cobertura .lst, linha de base, tabela de mutações)."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import run_unit_tests as rut

SDK_DIR = ROOT / ".deps/inochi2d/source/inochi2d"
EVIDENCE = ROOT / "docs/evidencias/etapas/dados/q02"


def lst(source: str, counts: list) -> str:
    """Arquivo .lst como o druntime grava: contagem|código; linhas sem código ficam com a contagem vazia."""
    body = "\n".join((f"{c:7d}|x" if c is not None else "       |") for c in counts)
    return body + f"\n{source} is 50% covered\n"


class LstTests(unittest.TestCase):
    def test_counts_executed_and_executable_lines(self):
        self.assertEqual(rut.parse_lst(lst("a.d", [0, 3, None, 1, 0])), (2, 4))

    def test_file_without_code(self):
        self.assertIsNone(rut.parse_lst("       |module x;\na.d has no code\n"))

    def test_report_matches_modules_by_sdk_suffix(self):
        temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temp)
        source = "/w/.deps/inochi2d/source/inochi2d/math/triangle.d"
        (temp / "-w-x-triangle.lst").write_text(lst(source, [1, 1, 0, 1]), encoding="utf-8")
        outro = "/w/.deps/outro/source/inochi2d/math/transform.d.bak"
        (temp / "-w-outro.lst").write_text(lst(outro, [1]), encoding="utf-8")
        report = rut.coverage_report(temp)
        rows = {r["arquivo"]: r for r in report["modulos"]}
        self.assertEqual(report["medidos"], 1)
        self.assertEqual(rows["math/triangle.d"]["percentual"], 75.0)
        self.assertEqual(rows["math/transform.d"]["linhas"], 0)
        self.assertTrue(rows["math/transform.d"]["abaixo_da_linha_de_base"])

    def test_windows_paths_are_normalized(self):
        temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temp)
        source = r"C:\w\.deps\inochi2d\source\inochi2d\fmt\binfmt.d"
        (temp / "binfmt.lst").write_text(lst(source, [1, 1]), encoding="utf-8")
        rows = {r["arquivo"]: r for r in rut.coverage_report(temp)["modulos"]}
        self.assertEqual(rows["fmt/binfmt.d"]["percentual"], 100.0)


class CoverageConfigTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(rut.COVERAGE.read_text(encoding="utf-8"))

    def test_targets_follow_audit_q05_by_area(self):
        expected = {"geometria": 80, "parametros": 80, "fisica": 70, "serializacao": 70}
        for module in self.config["modulos"]:
            self.assertEqual(module["meta"], expected[module["area"]], module)

    def test_modules_are_unique_and_have_baseline(self):
        names = [m["arquivo"] for m in self.config["modulos"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(isinstance(m["linha_de_base"], float) for m in self.config["modulos"]))
        self.assertEqual(set(m["area"] for m in self.config["modulos"]),
                         {"geometria", "parametros", "fisica", "serializacao"})

    def test_sdk_matches_lock(self):
        lock = json.loads((ROOT / "BASE.lock").read_text(encoding="utf-8"))
        sdk = next(d for d in lock["dub_dependencies"] if d["name"] == "inochi2d")
        self.assertEqual(self.config["sdk"]["commit"], sdk["commit"])
        self.assertEqual(self.config["sdk"]["versao"], sdk["version"])

    def test_format_round_trips_and_is_one_module_per_line(self):
        text = rut.format_coverage_config(self.config)
        self.assertEqual(json.loads(text), self.config)
        self.assertEqual(text, rut.COVERAGE.read_text(encoding="utf-8"))

    @unittest.skipUnless(SDK_DIR.is_dir(), "SDK fixado não obtido (.deps)")
    def test_modules_exist_in_pinned_sdk(self):
        for module in self.config["modulos"]:
            self.assertTrue((SDK_DIR / module["arquivo"]).is_file(), module["arquivo"])


class MutationTableTests(unittest.TestCase):
    def test_ids_unique_and_cover_all_areas(self):
        ids = [m["id"] for m in rut.MUTATIONS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 16)
        self.assertEqual({m["area"] for m in rut.MUTATIONS}, {"geometria", "parametros", "fisica", "serializacao"})
        self.assertTrue(all(m["de"] != m["para"] for m in rut.MUTATIONS))

    @unittest.skipUnless(SDK_DIR.is_dir(), "SDK fixado não obtido (.deps)")
    def test_each_snippet_occurs_exactly_once_in_pinned_sdk(self):
        for m in rut.MUTATIONS:
            text = (SDK_DIR / m["arquivo"]).read_text(encoding="utf-8")
            self.assertEqual(text.count(m["de"]), 1, m["id"])

    def test_non_unique_snippet_is_reported_and_sdk_copy_restored(self):
        temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temp)
        deps = temp / "deps"
        target = deps / "inochi2d/source/inochi2d/math/x.d"
        target.parent.mkdir(parents=True)
        target.write_text("a\na\n", encoding="utf-8")
        table = [{"id": "T1", "area": "geometria", "arquivo": "math/x.d", "de": "a\n", "para": "b\n"}]
        with mock.patch.object(rut, "MUTATIONS", table), mock.patch.object(rut, "build") as build:
            result = rut.mutation_check(deps, temp / "work", temp / "corpus", True)
        self.assertEqual(result[0]["resultado"], "trecho_nao_unico")
        build.assert_not_called()
        self.assertEqual(target.read_text(encoding="utf-8"), "a\na\n")

    def test_mutation_that_keeps_suite_green_is_flagged(self):
        temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temp)
        deps = temp / "deps"
        target = deps / "inochi2d/source/inochi2d/math/x.d"
        target.parent.mkdir(parents=True)
        target.write_text("return 1;\n", encoding="utf-8")
        table = [{"id": "T1", "area": "geometria", "arquivo": "math/x.d", "de": "return 1;", "para": "return 2;"}]
        seen = []

        def fake_build(output, deps_dir, coverage, sdk_dir=None):
            seen.append((sdk_dir / "source/inochi2d/math/x.d").read_text(encoding="utf-8"))
            return mock.Mock(returncode=0, stdout="", stderr="")

        green = (mock.Mock(returncode=0), {"casos": [{"id": "X", "resultado": "aprovado"}]})
        with mock.patch.object(rut, "MUTATIONS", table), mock.patch.object(rut, "build", fake_build), \
                mock.patch.object(rut, "run_suite", return_value=green):
            result = rut.mutation_check(deps, temp / "work", temp / "corpus", True)
        self.assertEqual(seen, ["return 2;\n"])
        self.assertEqual(result[0]["resultado"], "NAO_DETECTADA")
        self.assertEqual(target.read_text(encoding="utf-8"), "return 1;\n", "o SDK original não é tocado")


@unittest.skipUnless((EVIDENCE / "linux-gl.json").is_file(), "evidência Q02 ainda não gravada")
class EvidenceTests(unittest.TestCase):
    """A evidência gravada e a documentação da etapa precisam citar os mesmos casos."""

    def test_every_case_and_finding_is_documented(self):
        report = json.loads((EVIDENCE / "linux-gl.json").read_text(encoding="utf-8"))
        casos = (ROOT / "tests/casos/etapas/Q02.md").read_text(encoding="utf-8")
        evidencia = (ROOT / "docs/evidencias/etapas/Q02.md").read_text(encoding="utf-8")
        for case in report["suite"]["casos"]:
            self.assertIn(f"`{case['id']}`", casos, case["id"])
        import re
        tags = {t for c in report["suite"]["casos"] for t in re.findall(r"Q02-[A-Z]+-[A-Z]+", c["observacao"])}
        self.assertGreaterEqual(len(tags), 15)
        for tag in tags:
            self.assertIn(tag, evidencia, tag)

    def test_recorded_runs_are_green(self):
        for name in ("linux-gl.json", "linux-sem-gl.json"):
            report = json.loads((EVIDENCE / name).read_text(encoding="utf-8"))
            self.assertEqual(report["resultado"], "aprovado", name)
            self.assertEqual(report["suite"]["reprovados"], 0, name)
        mutations = json.loads((EVIDENCE / "mutacoes-local.json").read_text(encoding="utf-8"))
        self.assertEqual(len(mutations["mutacoes"]), len(rut.MUTATIONS))
        self.assertTrue(all(m["resultado"] == "detectada" for m in mutations["mutacoes"]))


if __name__ == "__main__":
    unittest.main()
