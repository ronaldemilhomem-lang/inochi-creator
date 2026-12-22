"""License inventory policy, coverage, hashes and generated outputs (P01)."""
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import license_audit as la

MIT = "MIT License\n\nCopyright (c) <year> <copyright holders>\n\nPermission is hereby granted.\n"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Fixture:
    """Minimal repository: one app, one font, one D package, one blocked image."""

    def __init__(self, base: Path):
        self.root = base / "repo"
        files = {"LICENSE": b"BSD-2 text\n", "res/font.ttf": b"font", "res/font-LICENSE": b"OFL text\n",
                 "res/ui/brand.png": b"art", "docs/licencas/textos/spdx/MIT.txt": MIT.encode(),
                 "source/app.d": b'auto f = import("font.ttf");\n'}
        for rel, data in files.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        dep_license = self.root / ".deps/pkg/LICENSE"
        dep_license.parent.mkdir(parents=True)
        dep_license.write_bytes(b"pkg license\n")
        lock = {"creator": {"repository": "https://example.invalid/app", "commit": "a" * 40},
                "dub_dependencies": [{"name": "pkg", "version": "1.0.0", "repository": "https://example.invalid/pkg",
                                      "commit": "b" * 40, "role": "linked_windows",
                                      "license_files": [{"file": "LICENSE", "sha256": digest(b"pkg license\n")}]}],
                "reproducibility": {"windows": {"inputs": {"source_tree": "c" * 40},
                                                "reference_outputs_sha256": {"app.exe": "d" * 64}}}}
        (self.root / "BASE.lock").write_text(json.dumps(lock), encoding="utf-8")
        policy = {"aprovadas": ["MIT", "BSD-2-Clause", "OFL-1.1"], "propostas_permissivas": ["FTL"],
                  "exigem_avaliacao": ["GPL"], "bloqueadas": ["LicenseRef-Brand"], "teste_apenas": ["CC-BY-4.0"]}
        self.inventory = {
            "schema_version": 1, "registrado_em": "2026-12-01", "politica": policy,
            "textos_padrao": {"MIT": "docs/licencas/textos/spdx/MIT.txt"},
            "textos_sha256": {"docs/licencas/textos/spdx/MIT.txt": digest(MIT.encode())},
            "componentes": [
                {"id": "app", "nome": "App", "tipo": "aplicacao", "origem": {"type": "repositorio"},
                 "arquivos": [{"caminho": "LICENSE", "sha256": digest(b"BSD-2 text\n")}], "distribuido": "sim",
                 "vinculo": "executavel", "licenca_declarada": "BSD-2-Clause", "licenca_concluida": "BSD-2-Clause",
                 "copyright": ["Copyright App"], "avisos": [{"caminho": "LICENSE", "sha256": digest(b"BSD-2 text\n")}],
                 "status": "aprovado"},
                {"id": "fonte", "nome": "Font", "tipo": "fonte", "origem": {"type": "repositorio"},
                 "arquivos": [{"caminho": "res/font.ttf", "sha256": digest(b"font")}], "distribuido": "sim",
                 "vinculo": "embutido", "licenca_declarada": "OFL-1.1", "licenca_concluida": "OFL-1.1", "copyright": [],
                 "avisos": [{"caminho": "res/font-LICENSE", "sha256": digest(b"OFL text\n")}], "status": "aprovado"},
                {"id": "marca", "nome": "Brand", "tipo": "imagem", "origem": {"type": "repositorio"},
                 "arquivos": [{"caminho": "res/ui/brand.png", "sha256": digest(b"art")}], "distribuido": "bloqueado",
                 "vinculo": "embutido", "licenca_declarada": "LicenseRef-Brand", "licenca_concluida": "LicenseRef-Brand",
                 "copyright": [], "avisos": [], "status": "bloqueado"},
                {"id": "dub:pkg", "nome": "pkg", "tipo": "biblioteca-d", "origem": {"type": "dub", "pacote": "pkg"},
                 "arquivos": [], "distribuido": "sim", "vinculo": "estatico", "licenca_declarada": "MIT",
                 "licenca_concluida": "MIT", "copyright": ["Copyright Pkg"],
                 "avisos": [{"pacote": "pkg", "caminho": "LICENSE", "sha256": digest(b"pkg license\n")},
                            {"texto_padrao": "MIT"}], "status": "aprovado"}]}
        self.save()

    def save(self):
        path = self.root / "docs/licencas/inventario.json"
        path.write_text(json.dumps(self.inventory), encoding="utf-8")

    def context(self):
        return la.Context(self.root, self.root / ".deps", set())


class ExpressionTests(unittest.TestCase):
    def test_valid_and_invalid_expressions(self):
        self.assertEqual(la.license_ids("(MIT OR Apache-2.0) AND LicenseRef-X"), ["MIT", "Apache-2.0", "LicenseRef-X"])
        for bad in ("MIT AND", "AND MIT", "MIT Apache-2.0", "(MIT", "Foo-1.0"):
            with self.assertRaises(la.AuditError):
                la.license_ids(bad)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.fixture = Fixture(Path(self.temp.name))

    def test_fixture_passes_but_is_not_distributable(self):
        report = la.check(self.fixture.context())
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["blocked_assets"], ["marca"])
        self.assertFalse(report["distribution_approved"])

    def test_tampered_file_and_uncovered_resource_are_errors(self):
        (self.fixture.root / "res/font.ttf").write_bytes(b"changed")
        (self.fixture.root / "res/new.png").write_bytes(b"new")
        errors = la.check(self.fixture.context())["errors"]
        self.assertTrue(any("hash divergente" in e for e in errors))
        self.assertTrue(any("res/new.png" in e for e in errors))

    def test_marca_fora_do_build_nao_pode_ser_embutida(self):
        marca = next(c for c in self.fixture.inventory["componentes"] if c["id"] == "marca")
        marca.update(distribuido="nao", vinculo="nenhum", status="nao_distribuido")
        self.fixture.save()
        self.assertEqual(la.check(self.fixture.context())["errors"], [])
        (self.fixture.root / "source/b.d").write_text('auto b = import("ui/brand.png");\n', encoding="utf-8")
        rc = self.fixture.root / "build-aux/windows/app.rc"
        rc.parent.mkdir(parents=True)
        rc.write_text('IDI_ICON1 ICON "../../res/ui/brand.png"\n', encoding="utf-8")
        errors = la.check(self.fixture.context())["errors"]
        self.assertTrue(any("embutido via import()" in e for e in errors), errors)
        self.assertTrue(any("é o ícone de app.rc" in e for e in errors), errors)

    def test_status_must_follow_policy(self):
        inventory = copy.deepcopy(self.fixture.inventory)
        inventory["componentes"][1]["licenca_concluida"] = "FTL"
        self.fixture.inventory = inventory
        self.fixture.save()
        errors = la.check(self.fixture.context())["errors"]
        self.assertTrue(any("esperado proposto" in e for e in errors))

    def test_distributed_component_needs_notice(self):
        self.fixture.inventory["componentes"][0]["avisos"] = []
        self.fixture.save()
        self.assertTrue(any("sem aviso" in e for e in la.check(self.fixture.context())["errors"]))

    def test_notices_deduplicate_and_strip_spdx_placeholder(self):
        text = la.notices_text(self.fixture.context())
        self.assertIn("* pkg", text)
        self.assertNotIn("<copyright holders>", text)
        self.assertNotIn("Brand", text)
        self.assertEqual(text, la.notices_text(self.fixture.context()))

    def test_sbom_describes_outputs_and_declares_license_refs(self):
        doc = la.sbom_document(self.fixture.context())
        self.assertEqual(doc["spdxVersion"], "SPDX-2.3")
        described = [r for r in doc["relationships"] if r["relationshipType"] == "DESCRIBES"]
        self.assertEqual(len(described), 1)
        self.assertEqual([x["licenseId"] for x in doc["hasExtractedLicensingInfos"]], ["LicenseRef-Brand"])
        output = next(p for p in doc["packages"] if p["name"] == "app.exe")
        self.assertEqual(output["checksums"][0]["algorithm"], "SHA256")

    def test_cli_check_reports_errors_with_exit_code(self):
        (self.fixture.root / "res/extra.bin").write_bytes(b"x")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(la.main(["check", "--root", str(self.fixture.root)]), 1)


if __name__ == "__main__":
    unittest.main()
