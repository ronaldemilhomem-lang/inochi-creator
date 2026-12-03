"""A06: pacote de referência (tools/a06_package.py). A instalação real roda no Windows do CI."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import a06_package as package  # noqa: E402

AUDIT = {"distribution_approved": False, "blocked_assets": ["marca-inochi2d"],
         "distributed_not_approved": ["runtime:msvc=requer_decisao"]}


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.out = self.temp / "out"
        self.out.mkdir()
        (self.out / "inochi-creator.exe").write_bytes(b"MZ editor")
        (self.out / "SDL2.dll").write_bytes(b"MZ sdl")
        (self.out / "inochi-creator-automacao.exe").write_bytes(b"MZ teste")
        (self.out / "build.log").write_text("x")

    def test_package_is_deterministic_and_lists_every_file(self):
        first = package.build(self.out, self.temp / "a", "0123456789abcdef", AUDIT)
        second = package.build(self.out, self.temp / "b", "0123456789abcdef", AUDIT)
        self.assertEqual(first["zip_sha256"], second["zip_sha256"])
        self.assertEqual(first["zip"], "InochiVTuber-referencia-0123456789ab.zip")
        with zipfile.ZipFile(self.temp / "a" / first["zip"]) as archive:
            names = archive.namelist()
            manifest = json.loads(archive.read("InochiVTuber-referencia/MANIFESTO.json"))
            readme = archive.read("InochiVTuber-referencia/LEIA-ME.txt").decode("utf-8")
        self.assertEqual(names, sorted(names))
        self.assertEqual(sorted(manifest["arquivos"]),
                         ["LEIA-ME.txt", "LICENSE", "SBOM-windows-x64.spdx.json", "SDL2.dll",
                          "THIRD-PARTY-NOTICES.txt", "inochi-creator.exe"])
        self.assertEqual(manifest["ignorados_de_out"], ["build.log", "inochi-creator-automacao.exe"])
        self.assertFalse(manifest["distribuicao_aprovada"])
        self.assertIn("NÃO DISTRIBUA", readme)
        self.assertIn("marca-inochi2d", readme)

    def test_blockers_match_the_license_audit(self):
        import subprocess
        inventory = json.loads((ROOT / "docs/licencas/inventario.json").read_text(encoding="utf-8"))
        mine = package.distribution_blockers(inventory)
        audit = json.loads(subprocess.run([sys.executable, str(ROOT / "tools/license_audit.py"), "check"],
                                          capture_output=True, text=True).stdout)
        self.assertEqual(mine["blocked_assets"], audit["blocked_assets"])
        self.assertEqual(mine["distributed_not_approved"], audit["distributed_not_approved"])
        self.assertFalse(mine["distribution_approved"])

    def test_missing_executable_is_refused(self):
        (self.out / "inochi-creator.exe").unlink()
        with self.assertRaises(ValueError):
            package.build(self.out, self.temp / "a", "c" * 40, AUDIT)

    def test_extraction_check_catches_missing_changed_and_extra_files(self):
        result = package.build(self.out, self.temp / "a", "c" * 40, AUDIT)
        target = self.temp / "x"
        with zipfile.ZipFile(self.temp / "a" / result["zip"]) as archive:
            archive.extractall(target)
        app = target / package.TOP
        self.assertEqual(package.verify_extracted(app, result["manifesto"]), [])
        (app / "SDL2.dll").write_bytes(b"outro")
        (app / "LICENSE").unlink()
        (app / "extra.dll").write_bytes(b"?")
        problems = package.verify_extracted(app, result["manifesto"])
        self.assertIn("hash divergente: SDL2.dll", problems)
        self.assertIn("ausente: LICENSE", problems)
        self.assertIn("inesperado: extra.dll", problems)

    def test_install_test_refuses_outside_windows(self):
        if sys.platform == "win32":
            self.skipTest("Windows executa de verdade")
        self.assertEqual(package.main(["install-test", "--zip", "x.zip", "--model", "m.inx", "--report",
                                       str(self.temp / "r.json")]), 2)


if __name__ == "__main__":
    unittest.main()
