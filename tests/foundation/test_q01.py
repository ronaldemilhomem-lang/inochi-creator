"""Q01 corpus and readiness gate.

CorpusTests vêm do PR #2 (commit 9f6920e) sem alteração. QualityGateTests foram adaptados
ao portão unificado (tools/check_q01.py sobre docs/qualidade/metas.json).
"""
import contextlib
import csv
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import q01_fixtures as fx
import check_q01 as quality
import inx_inspect
import license_audit as la


class CorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = fx.corpus()

    def test_all_invalid_corpus_inputs_are_rejected_by_structural_check(self):
        for name, (data, meta) in self.corpus.items():
            if not meta["valid"]:
                with self.subTest(name=name), self.assertRaises((ValueError, KeyError)):
                    fx.inspect(data)

    def test_generated_bytes_match_reviewed_manifest(self):
        recorded = json.loads(fx.MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(fx.manifest_for(self.corpus), recorded)

    def test_generator_does_not_overwrite_an_existing_different_project(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "chibi-30.inx"
            target.write_bytes(b"project that must survive")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                fx.main(["generate", "--output", directory])
            self.assertEqual(target.read_bytes(), b"project that must survive")

    def test_project_inspector_agrees_with_generator(self):
        # Os dois leitores precisam concordar: mesmas contagens nos válidos, recusa nos 7 inválidos.
        for name, (data, meta) in self.corpus.items():
            with self.subTest(name=name):
                try:
                    report = inx_inspect.inspect(data)
                except inx_inspect.InxError:
                    self.assertFalse(meta["valid"])
                    continue
                if meta["valid"]:
                    self.assertEqual(inx_inspect.problems(report), [])
                    self.assertEqual((report["drawables"], report["vertices"], report["triangles"],
                                      report["parameters"], report["textures"]),
                                     (meta["layers"], meta["vertices"], meta["triangles"],
                                      meta["parameters"], meta["textures"]))
                else:
                    self.assertTrue(inx_inspect.problems(report), "inválido aceito pelo inspetor")


class QualityGateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("docs/qualidade/metas.json", "docs/dependencias.csv",
                     "tests/fixtures/q01/manifest.json", "tests/fixtures/q01/LICENSE",
                     "docs/evidencias/etapas/dados/q01/hardware-profile-ci-runner.json",
                     "docs/evidencias/etapas/dados/q01/perfil-minimo-galaxy-book4.json",
                     "docs/evidencias/etapas/dados/q01/perfil-galaxy-book4-colado-role-recomendado.json",
                     "docs/decisoes/ADR-006-perfil-recomendado-adiado.md",
                     "docs/decisoes/ADR-008-perfil-recomendado-adiado-q12.md"):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        # Estado de partida dos cenários: Q01 em andamento e sem máquina registrada.
        self.set_stage_status("Q01", "em_andamento")
        self.edit_profiles(lambda p: p["minimo"].update(registro=None))

    def set_stage_status(self, stage: str, status: str):
        path = self.root / "docs/dependencias.csv"
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            fields, rows = reader.fieldnames, list(reader)
        next(r for r in rows if r["etapa"] == stage)["status"] = status
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    def edit_profiles(self, change):
        path = self.root / "docs/qualidade/metas.json"
        metas = json.loads(path.read_text(encoding="utf-8"))
        change({p["id"]: p for p in metas["perfis_hardware"]})
        path.write_text(json.dumps(metas), encoding="utf-8")

    def set_records(self, records: dict):
        path = self.root / "docs/qualidade/metas.json"
        metas = json.loads(path.read_text(encoding="utf-8"))
        for profile in metas["perfis_hardware"]:
            profile["registro"] = records.get(profile["id"])
        path.write_text(json.dumps(metas), encoding="utf-8")

    def qualifying(self, role: str) -> dict:
        cores, gib = (6, 16) if role == "recomendado" else (4, 8)
        return {"role": role, "windows": {"caption": "Microsoft Windows 11 Home"}, "virtual_machine": False,
                "cpu": [{"name": f"CPU {cores}C", "cores": cores, "logical": cores * 2}],
                "memory": {"total_bytes": gib * 1024**3},
                "gpus": [{"name": "GPU", "driver_version": "31.0.15.5222"}],
                "disks": [{"model": "SSD", "media": "SSD", "bus": "NVMe", "size_bytes": 512 * 10**9}],
                "cameras": [], "power_plan": "Balanced",
                "graphics_api": {"opengl_version": "4.6.0 - Build 31.0", "renderer": "Intel(R) UHD Graphics"},
                "workload": {"backend": "SDL2/OpenGL 3.2", "resolution": [1280, 720], "capture_mode": "nenhuma"}}

    def write_record(self, name: str, record: dict) -> str:
        path = self.root / "docs/evidencias/etapas/dados/q01" / name
        path.write_bytes(b"\xef\xbb\xbf" + json.dumps(record).encode())  # como o PowerShell 5.1 grava
        return path.relative_to(self.root).as_posix()

    def test_definitions_pass_but_missing_hardware_blocks(self):
        report = quality.check(self.root)
        self.assertFalse(report["q01_ready"])
        self.assertEqual(report["hardware_blockers"], ["minimo: máquina real ainda não registrada"])
        self.assertEqual([d["prazo_etapa"] for d in report["deferred_profiles"]], ["Q12"])
        self.assertEqual((report["synthetic_models"], report["invalid_inputs"]), (3, 7))

    def test_cannot_mark_q01_complete_with_missing_hardware(self):
        self.set_stage_status("Q01", "concluido")
        with self.assertRaisesRegex(ValueError, "sem perfis de referência"):
            quality.check(self.root)

    def test_real_minimum_and_deferred_recommended_make_q01_ready(self):
        self.edit_profiles(lambda p: p["minimo"].update(registro=self.write_record("m.json", self.qualifying("minimo"))))
        self.set_stage_status("Q01", "concluido")
        report = quality.check(self.root)
        self.assertTrue(report["q01_ready"])
        self.assertEqual(report["deferred_profiles"][0]["id"], "recomendado")

    def test_deferral_deadline_stage_cannot_finish_without_recommended(self):
        self.edit_profiles(lambda p: p["minimo"].update(registro=self.write_record("m.json", self.qualifying("minimo"))))
        # ADR-008: o prazo passou da P19 para a Q12; a P19 pode fechar, a Q12 não
        self.set_stage_status("P19", "concluido")
        quality.check(self.root)
        self.set_stage_status("Q12", "concluido")
        with self.assertRaisesRegex(ValueError, "Q12 marcada como concluída sem o perfil recomendado"):
            quality.check(self.root)

    def test_invalid_deferrals_are_refused(self):
        adiado = {"decisao": "docs/decisoes/ADR-008-perfil-recomendado-adiado-q12.md", "prazo_etapa": "Q12"}
        cases = {
            "não pode ser adiado": lambda p: p["minimo"].update(adiado=dict(adiado)),
            "sem decisão registrada": lambda p: p["recomendado"]["adiado"].update(decisao="docs/nao-existe.md"),
            "etapa-prazo inválida": lambda p: p["recomendado"]["adiado"].update(prazo_etapa="Z99"),
        }
        original = (self.root / "docs/qualidade/metas.json").read_text(encoding="utf-8")
        for message, change in cases.items():
            with self.subTest(message):
                (self.root / "docs/qualidade/metas.json").write_text(original, encoding="utf-8")
                self.edit_profiles(change)
                with self.assertRaisesRegex(ValueError, message):
                    quality.check(self.root)

    def test_real_ci_runner_profile_does_not_qualify(self):
        ci = "docs/evidencias/etapas/dados/q01/hardware-profile-ci-runner.json"
        self.set_records({"minimo": ci, "recomendado": ci})
        report = quality.check(self.root)
        self.assertFalse(report["q01_ready"])

    def test_server_vm_and_software_renderer_are_blocked(self):
        record = self.qualifying("recomendado")
        record["windows"]["caption"] = "Microsoft Windows Server 2022 Datacenter"
        record["virtual_machine"] = True
        record["graphics_api"] = {"opengl_version": "1.1.0", "renderer": "GDI Generic"}
        self.set_records({"minimo": self.write_record("m.json", self.qualifying("minimo")),
                          "recomendado": self.write_record("r.json", record)})
        blockers = " | ".join(quality.check(self.root)["hardware_blockers"])
        for expected in ("Windows 10/11", "máquina virtual", "abaixo de 3.2", "por software"):
            self.assertIn(expected, blockers)

    def test_two_qualifying_records_make_q01_ready(self):
        self.set_records({"minimo": self.write_record("m.json", self.qualifying("minimo")),
                          "recomendado": self.write_record("r.json", self.qualifying("recomendado"))})
        report = quality.check(self.root)
        self.assertEqual(report["hardware_blockers"], [])
        self.assertTrue(report["q01_ready"])

    def test_same_pc_cannot_be_minimum_and_recommended(self):
        # Mesmo notebook coletado duas vezes; na segunda havia um pen drive ligado e a memória
        # visível variou alguns MB. Continua sendo o mesmo hardware.
        minimo = self.qualifying("minimo")
        minimo["memory"]["total_bytes"] = 8258064384
        recomendado = json.loads(json.dumps(minimo))
        recomendado["role"] = "recomendado"
        recomendado["memory"]["total_bytes"] -= 4 * 1024**2
        recomendado["disks"].append({"model": "Pen drive USB 3.0", "media": "Unspecified", "bus": "USB",
                                     "size_bytes": 128 * 10**9})
        self.set_records({"minimo": self.write_record("m.json", minimo),
                          "recomendado": self.write_record("r.json", recomendado)})
        report = quality.check(self.root)
        self.assertFalse(report["q01_ready"])
        self.assertEqual(len(report["hardware_blockers"]), 1)
        self.assertIn("mesmo hardware", report["hardware_blockers"][0])

    def test_repository_registers_owner_notebook_as_minimum(self):
        report = quality.check(ROOT)
        self.assertEqual((report["q01_ready"], report["q01_status"], report["hardware_blockers"]), (True, "concluido", []))
        self.assertEqual([d["id"] for d in report["deferred_profiles"]], ["recomendado"])
        metas = json.loads((ROOT / "docs/qualidade/metas.json").read_text(encoding="utf-8"))
        minimo = next(p for p in metas["perfis_hardware"] if p["id"] == "minimo")
        record = json.loads((ROOT / minimo["registro"]).read_text(encoding="utf-8"))
        self.assertEqual((record["role"], record["cpu"][0]["name"], record["virtual_machine"]),
                         ("minimo", "Intel(R) Processor U300", False))
        self.assertEqual(record["correcao_de_papel"]["papel_original"], "recomendado")

    def test_role_correction_must_match_untouched_original(self):
        record_path = "docs/evidencias/etapas/dados/q01/perfil-minimo-galaxy-book4.json"
        self.edit_profiles(lambda p: p["minimo"].update(registro=record_path))
        self.assertEqual(quality.check(self.root)["hardware_blockers"], [])
        good = (self.root / record_path).read_text(encoding="utf-8")
        original = self.root / "docs/evidencias/etapas/dados/q01/perfil-galaxy-book4-colado-role-recomendado.json"
        changes = {
            "difere do original": lambda r: r["cpu"][0].update(cores=8),
            "sem autorização": lambda r: r["correcao_de_papel"].pop("autorizacao"),
            "papel original declarado": lambda r: r["correcao_de_papel"].update(papel_original="ci"),
        }
        for message, change in changes.items():
            with self.subTest(message):
                record = json.loads(good)
                change(record)
                (self.root / record_path).write_text(json.dumps(record), encoding="utf-8")
                self.assertIn(message, " | ".join(quality.check(self.root)["hardware_blockers"]))
        (self.root / record_path).write_text(good, encoding="utf-8")
        original.write_bytes(original.read_bytes() + b" ")
        self.assertIn("hash divergente", " | ".join(quality.check(self.root)["hardware_blockers"]))

    def test_relaxed_release_gate_is_refused(self):
        path = self.root / "docs/qualidade/metas.json"
        metas = json.loads(path.read_text(encoding="utf-8"))
        metas["liberacao_estavel"]["S2_conhecidos"] = 3
        path.write_text(json.dumps(metas), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "relaxado"):
            quality.check(self.root)


class LicensePolicyTests(unittest.TestCase):
    def test_test_models_accept_approved_bsd_but_not_proposed_ftl(self):
        policy = {"teste_apenas": ["CC-BY-4.0"], "aprovadas": ["BSD-2-Clause"]}
        model = {"tipo": "modelo-teste", "licenca_concluida": "BSD-2-Clause"}
        self.assertEqual(la.expected_status(model, policy), "aprovado_teste")
        model["licenca_concluida"] = "FTL"
        self.assertEqual(la.expected_status(model, policy), "requer_decisao")


if __name__ == "__main__":
    unittest.main()
