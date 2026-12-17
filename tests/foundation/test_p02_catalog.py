"""P02: rejeições do catálogo de rigging e conferência contra um repositório Git local."""
import copy
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from p02_catalog import CATALOG, CatalogError, check, iso, load, measure, verify_candidate  # noqa: E402

from p02_catalog import HISTORICO_ID, evidencia_historica, verify  # noqa: E402

HAS_GIT = shutil.which("git") is not None


def run_git(repo, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_AUTHOR_DATE="2026-01-02T03:04:05+00:00", GIT_COMMITTER_DATE="2026-01-02T03:04:05+00:00",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True, env=env).stdout.strip()


class CatalogCheckTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load(CATALOG)

    def cand(self, cid):
        return next(c for c in self.catalog["candidatos"] if c["id"] == cid)

    def rejects(self, text):
        with self.assertRaisesRegex(CatalogError, text):
            check(self.catalog, ROOT)

    def test_versioned_catalog_is_valid_and_covers_plan_candidates(self):
        summary = check(self.catalog, ROOT)
        self.assertEqual(summary["candidatos"], 17)
        self.assertEqual(summary["simbolos"], 58)
        self.assertEqual(summary["arquivos_externos_no_repositorio"], 0)
        ids = {c["id"] for c in self.catalog["candidatos"]}
        # Os três nomes citados na R03/R04 do plano (OpenBone tem dois projetos homônimos).
        self.assertTrue({"rigby2d", "libretoon", "openbone-uxcentury", "openbone-samlinb"} <= ids)
        self.assertEqual(summary["decisoes"]["reaproveitar"], 0)

    def test_rejects_copyleft_candidate_marked_for_adaptation(self):
        self.cand("animeeffects")["decisao"] = "adaptar"
        self.rejects("incompatível com licença copyleft")

    def test_rejects_copyleft_symbol_marked_for_adaptation(self):
        self.cand("synfig")["simbolos"][0]["decisao"] = "adaptar"
        self.rejects("incompatível com licença copyleft")

    def test_rejects_unlicensed_code_used_as_reference(self):
        self.cand("openbone-samlinb")["decisao"] = "referencia"
        self.rejects("incompatível com licença ausente")

    def test_rejects_nonfree_runtime_unless_rejected(self):
        self.cand("spine-runtimes")["decisao"] = "referencia"
        self.rejects("incompatível com licença nao_livre")

    def test_rejects_missing_license_that_cites_a_file(self):
        self.cand("openbone-samlinb")["licenca"]["arquivo"] = "LICENSE"
        self.rejects("licença ausente não pode citar arquivo")

    def test_rejects_unknown_plan_step(self):
        self.cand("godot")["simbolos"][0]["etapa"] = "Z99"
        self.rejects("etapa inexistente")

    def test_rejects_non_github_source_and_short_commit(self):
        self.cand("godot")["repositorio"] = "https://example.com/godot"
        self.rejects("repositório deve ser")
        self.catalog = load(CATALOG)
        self.cand("godot")["commit"] = "8bcb7986"
        self.rejects("40 hexadecimais")

    def test_rejects_candidate_without_mapped_symbols_or_risks(self):
        self.cand("iki")["simbolos"] = []
        self.rejects("precisa de símbolos")
        self.catalog = load(CATALOG)
        self.cand("iki")["riscos"] = []
        self.rejects("riscos não registrados")

    def test_rejects_traversal_and_incomplete_maturity(self):
        self.cand("iki")["simbolos"][0]["arquivo"] = "../x.ts"
        self.rejects("caminho inválido")
        self.catalog = load(CATALOG)
        del self.cand("iki")["maturidade"]["commits_365d"]
        self.rejects("maturidade incompleta")

    def test_detects_external_file_copied_into_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            shutil.copy(ROOT / "docs/dependencias.csv", root / "docs/dependencias.csv")
            copied = b"externo\n"
            (root / "source").mkdir()
            (root / "source/copiado.d").write_bytes(copied)
            catalog = copy.deepcopy(self.catalog)
            catalog["candidatos"] = [copy.deepcopy(self.cand("godot"))]
            catalog["candidatos"][0]["simbolos"][0]["sha256"] = hashlib.sha256(copied).hexdigest()
            with self.assertRaisesRegex(CatalogError, "código externo copiado.*source/copiado.d"):
                check(catalog, root)


@unittest.skipUnless(HAS_GIT, "git ausente")
class CatalogVerifyTests(unittest.TestCase):
    """Conferência offline: o mesmo código do verify contra um repositório file://."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.source = base / "origem"
        self.source.mkdir()
        run_git(self.source, "init", "-q")
        run_git(self.source, "config", "uploadpack.allowAnySHA1InWant", "true")
        run_git(self.source, "config", "uploadpack.allowFilter", "true")
        self.code = b"// cabecalho\nvoid solveIk(int a) {\n}\n"
        (self.source / "LICENSE").write_bytes(b"MIT License\n")
        (self.source / "ik.cpp").write_bytes(self.code)
        run_git(self.source, "add", ".")
        run_git(self.source, "commit", "-q", "-m", "um")
        self.commit = run_git(self.source, "rev-parse", "HEAD")
        self.work = base / "trabalho"
        self.cand = {
            "id": "local", "repositorio": self.source.as_uri(), "commit": self.commit,
            "licenca": {"spdx": "MIT", "categoria": "permissiva", "arquivo": "LICENSE",
                        "sha256": hashlib.sha256(b"MIT License\n").hexdigest()},
            "decisao": "referencia", "riscos": [{"id": "R", "descricao": "d"}],
            "simbolos": [{"eixo": "ik", "arquivo": "ik.cpp", "simbolo": "solveIk", "linha": 2,
                          "sha256": hashlib.sha256(self.code).hexdigest(), "decisao": "referencia",
                          "etapa": "P06", "nota": ""}],
            "maturidade": {"commits": 1, "autores_total": 1, "primeiro_commit": "2026-01-02T03:04:05+00:00",
                           "data_commit": "2026-01-02T03:04:05+00:00", "commits_365d": 1, "autores_365d": 1},
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_local_candidate_passes_check_and_verify(self):
        check({"schema_version": 1, "candidatos": [self.cand]}, ROOT, allow_local=True)
        result = verify_candidate(self.cand, self.work)
        self.assertTrue(result["ok"], result["problemas"])
        self.assertEqual(result["simbolos_conferidos"], 1)
        self.assertEqual(result["maturidade_medida"], self.cand["maturidade"])

    def test_detects_changed_hash_wrong_line_and_maturity(self):
        self.cand["simbolos"][0]["sha256"] = "0" * 64
        self.assertIn("SHA-256 divergente", " ".join(verify_candidate(self.cand, self.work)["problemas"]))
        self.cand["simbolos"][0]["sha256"] = hashlib.sha256(self.code).hexdigest()
        self.cand["simbolos"][0]["linha"] = 3
        self.assertIn("ausente em ik.cpp:3", " ".join(verify_candidate(self.cand, self.work)["problemas"]))
        self.cand["simbolos"][0]["linha"] = 2
        self.cand["maturidade"]["commits"] = 2
        self.assertIn("maturidade divergente", " ".join(verify_candidate(self.cand, self.work)["problemas"]))

    def test_declared_missing_license_is_contradicted_by_root_file(self):
        self.cand["licenca"] = {"spdx": "NOASSERTION", "categoria": "ausente", "arquivo": None, "sha256": None}
        self.assertIn("licença declarada ausente", " ".join(verify_candidate(self.cand, self.work)["problemas"]))

    def test_unknown_commit_fails_instead_of_using_another_revision(self):
        self.cand["commit"] = "1" * 40
        result = verify_candidate(self.cand, self.work)
        self.assertFalse(result["ok"])

    def test_dates_do_not_depend_on_git_version_or_timezone_text(self):
        # Git 2.56 (runners do CI) escreve 'Z'; Git 2.43 escreve '+00:00'.
        self.assertEqual(iso("2026-01-02T03:04:05Z"), iso("2026-01-02T03:04:05+00:00"))
        self.assertEqual(iso("2026-01-02T03:04:05Z").isoformat(), "2026-01-02T03:04:05+00:00")
        # Como texto, "03:00-05:00" viria antes; como instante, é 08:00 UTC, depois das 05:00 UTC.
        dates = ["2026-01-02T03:00:00-05:00", "2026-01-02T05:00:00+00:00"]
        self.assertEqual(min(dates, key=iso), "2026-01-02T05:00:00+00:00")

    def test_measure_counts_only_history_up_to_the_pinned_commit(self):
        (self.source / "ik.cpp").write_bytes(self.code + b"// depois\n")
        run_git(self.source, "commit", "-qam", "dois")
        repo = self.work / "medida"
        repo.mkdir(parents=True)
        run_git(repo, "init", "-q")
        run_git(repo, "fetch", "-q", self.source.as_uri(), "HEAD")
        self.assertEqual(measure(repo, self.commit)["commits"], 1)


class HistoricoP02(unittest.TestCase):
    def setUp(self):
        self.catalog = load(CATALOG)
        self.item = next(c for c in self.catalog["candidatos"] if c["id"] == HISTORICO_ID)

    @staticmethod
    def resultado(c, work, metrics):
        return {"id": c["id"], "ok": True, "simbolos_conferidos": len(c["simbolos"])}

    def test_historico_separado_da_contagem(self):
        with patch("p02_catalog.verify_candidate", side_effect=self.resultado) as remote:
            r = verify(self.catalog, ROOT, historico=True)
        self.assertEqual((remote.call_count, r["aprovados"], r["simbolos_conferidos"]), (16, 16, 56))
        self.assertEqual(r["historicos"][0]["simbolos_historicos"], 2)
        self.assertNotIn(HISTORICO_ID, [x["id"] for x in r["resultados"]])

    def test_padrao_continua_estrito(self):
        with patch("p02_catalog.verify_candidate", side_effect=self.resultado) as remote:
            r = verify(self.catalog, ROOT)
        self.assertEqual(remote.call_count, 17)
        self.assertEqual(r["historicos"], [])

    def test_mudanca_de_registro_exige_revisao(self):
        for campo in ("commit", "decisao", "repositorio", "maturidade", "simbolos"):
            c = copy.deepcopy(self.item)
            c[campo] = "adaptar"
            with self.subTest(campo=campo), self.assertRaises(CatalogError):
                evidencia_historica(c)

    def test_falha_de_outro_projeto_continua_bloqueando(self):
        with patch("p02_catalog.verify_candidate", return_value={
                "ok": False, "id": "libretoon", "simbolos_conferidos": 0}):
            r = verify(self.catalog, ROOT, {HISTORICO_ID, "libretoon"}, historico=True)
        self.assertEqual(r["reprovados"], ["libretoon"])
        self.assertEqual(r["aprovados"], 0)

    def test_sem_verificacao_remota_nao_passa(self):
        for only in ({HISTORICO_ID}, {"inexistente"}, set()):
            with self.assertRaises(CatalogError):
                verify(self.catalog, ROOT, only, historico=True)
        self.catalog["candidatos"].remove(self.item)
        with self.assertRaises(CatalogError):
            verify(self.catalog, ROOT, historico=True)


if __name__ == "__main__":
    unittest.main()
