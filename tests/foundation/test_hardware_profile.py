"""Q01: partes puras do coletor de hardware em Python e compatibilidade com o portão."""
import io
import json
from pathlib import Path
import struct
import sys
import unittest
from contextlib import redirect_stderr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import check_q01  # noqa: E402
import hardware_profile as hp  # noqa: E402


def processor_record(relationship: int, mask: int) -> bytes:
    # Relationship, Size, Flags, EfficiencyClass, Reserved[20], GroupCount (30), GROUP_AFFINITY (32)
    body = struct.pack("<IIBB20sHQH6x", relationship, 48, 0, 0, b"\0" * 20, 1, mask, 0)
    assert len(body) == 48
    return body


def smbios(*structures: bytes) -> bytes:
    table = b"".join(structures) + bytes([127, 4, 0, 0, 0, 0])
    return struct.pack("<BBBBI", 0, 3, 4, 0, len(table)) + table


def memory_device(size_word: int, speed: int, extended_mb: int = 0) -> bytes:
    formatted = bytearray(0x22)
    formatted[0], formatted[1] = 17, 0x22
    struct.pack_into("<H", formatted, 0x0C, size_word)
    struct.pack_into("<I", formatted, 0x1C, extended_mb)
    struct.pack_into("<H", formatted, 0x20, speed)
    return bytes(formatted) + b"DIMM 0\0SERIAL-NAO-LIDO\0\0"


class PureParsers(unittest.TestCase):
    def test_hybrid_cpu_counts_cores_threads_and_package(self):
        # Intel U300: 1 núcleo P com HT (2 threads) e 4 núcleos E; registro de cache no meio.
        cache = struct.pack("<II", 2, 24) + b"\0" * 16
        data = processor_record(3, 0b111111) + processor_record(0, 0b11) + cache
        data += b"".join(processor_record(0, 1 << bit) for bit in range(2, 6))
        self.assertEqual(hp.parse_processor_cores(data), (1, 5, 6))

    def test_smbios_memory_modules_without_serials(self):
        raw = smbios(bytes([0, 4, 0, 0]) + b"BIOS\0\0",          # tipo 0
                     memory_device(0x2000, 4267),                 # 8 GB
                     memory_device(0, 0),                         # slot vazio
                     memory_device(0x7FFF, 5600, extended_mb=32768))
        modules = hp.parse_smbios_memory(raw)
        self.assertEqual(modules, [{"capacity_bytes": 8 << 30, "configured_mhz": 4267},
                                   {"capacity_bytes": 32 << 30, "configured_mhz": 5600}])
        self.assertNotIn("SERIAL", json.dumps(modules))
        self.assertEqual(hp.parse_smbios_memory(b""), [])

    def test_windows_caption_matches_win32_caption(self):
        self.assertEqual(hp.windows_caption("Windows 10 Home Single Language", 26100, "Client"),
                         "Microsoft Windows 11 Home Single Language")
        self.assertEqual(hp.windows_caption("Windows 10 Pro", 19045, "Client"), "Microsoft Windows 10 Pro")
        self.assertEqual(hp.windows_caption("Windows Server 2022 Datacenter", 20348, "Server"),
                         "Microsoft Windows Server 2022 Datacenter")
        self.assertEqual(hp.architecture("AMD64"), "64-bit")

    def test_driver_date_vm_detection_and_disk_model(self):
        self.assertEqual(hp.driver_date("6-21-2006"), "2006-06-21")
        self.assertIsNone(hp.driver_date(None))
        self.assertTrue(hp.is_virtual("Microsoft Corporation", "Virtual Machine"))
        self.assertTrue(hp.is_virtual("innotek GmbH", "VirtualBox"))
        self.assertFalse(hp.is_virtual("SAMSUNG ELECTRONICS CO., LTD.", "750XGJ"))
        self.assertEqual(hp.disk_model("Msft", "Virtual Disk"), "Msft Virtual Disk")   # CI 46986202821
        self.assertEqual(hp.disk_model("SAMSUNG", "SAMSUNG MZ9L4256HCHQ"), "SAMSUNG MZ9L4256HCHQ")
        self.assertEqual(hp.disk_model("", "Virtual Disk"), "Virtual Disk")

    def test_identifier_guard_is_case_insensitive_and_ignores_short_values(self):
        self.assertEqual(hp.find_identifiers('{"x": "GALAXYBOOK-RONALD"}', ["galaxybook-ronald", "ab", ""]),
                         ["galaxybook-ronald"])
        self.assertEqual(hp.find_identifiers('{"x": 1}', ["Ronald"]), [])


class GateCompatibility(unittest.TestCase):
    def sections(self, **patch):
        base = {
            "windows": {"caption": "Microsoft Windows 11 Home Single Language", "version": "10.0.26100",
                        "build": "26100", "ubr": 1, "display_version": "24H2", "architecture": "64-bit"},
            "cpu": [{"name": "Intel(R) Processor U300", "cores": 5, "logical": 6, "max_mhz": 1200, "packages": 1}],
            "memory": {"total_bytes": 8 << 30, "modules": []},
            "gpus": [{"name": "Intel(R) UHD Graphics", "driver_version": "31.0.101.5592", "driver_date": "2024-06-01",
                      "vram_bytes": 128 << 20, "video_processor": "Intel(R) UHD Graphics Family",
                      "current_resolution": "1920x1080", "refresh_hz": 60}],
            "displays": [{"primary": True, "width": 1920, "height": 1080, "bits": 32}],
            "disks": [{"model": "SSD", "media": "SSD", "bus": "NVMe", "size_bytes": 256 << 30}],
            "cameras": [],
            "power_plan": "Equilibrado",
            "graphics_api": {"opengl_version": "4.6.0 - Build 31.0.101.5592", "renderer": "Intel(R) UHD Graphics",
                             "vendor": "Intel", "status": "native_wgl_observation_not_editor_acceptance", "error": None},
            "virtual_machine": False,
        }
        base.update(patch)
        return base

    def rules(self):
        return json.loads((ROOT / "docs/qualidade/metas.json").read_text(encoding="utf-8"))["regras_hardware"]

    def test_profile_has_every_required_field_and_passes_the_gate(self):
        profile = hp.build_profile("minimo", "", self.sections(), "2026-12-02")
        self.assertTrue(set(self.rules()["campos_obrigatorios"]) <= set(profile))
        self.assertEqual(profile["tool"], "tools/hardware_profile.py")
        self.assertEqual(check_q01.profile_blockers({"id": "minimo"}, profile, self.rules()), [])

    def test_gate_still_rejects_vm_software_gl_and_failed_sections(self):
        rules = self.rules()
        for patch, expected in (({"virtual_machine": True}, "máquina virtual"),
                                ({"power_plan": {"error": "x"}}, "plano de energia"),
                                ({"graphics_api": {"opengl_version": "1.1.0", "renderer": "GDI Generic"}}, "OpenGL 1.1.0"),
                                ({"windows": {"caption": "Microsoft Windows Server 2022 Datacenter"}}, "não é Windows 10/11")):
            profile = hp.build_profile("minimo", "", self.sections(**patch), "2026-12-02")
            blockers = " ".join(check_q01.profile_blockers({"id": "minimo"}, profile, rules))
            self.assertIn(expected, blockers)

    def test_comparison_with_powershell_profile_separates_strict_and_informative(self):
        reference = hp.build_profile("ci", "", self.sections(), "2026-12-02")
        same = hp.build_profile("ci", "", self.sections(), "2026-12-02")
        same["cpu"][0]["max_mhz"] = 4400                      # MHz: informativo
        same["displays"][0]["width"] = 1280                   # escala de DPI do .ps1: informativo
        same["memory"]["total_bytes"] += 1024                 # dentro de 1%
        strict, info = hp.compare_profiles(same, reference)
        self.assertEqual(strict, [])
        self.assertEqual(len(info), 2)
        changed = hp.build_profile("ci", "", self.sections(), "2026-12-02")
        changed["gpus"][0]["driver_version"] = "1.0"
        changed["graphics_api"] = {**changed["graphics_api"], "opengl_version": "3.3"}
        strict, _ = hp.compare_profiles(changed, reference)
        self.assertEqual([line.split(":")[0] for line in strict], ["gpus", "graphics_api.opengl_version"])

    def test_non_windows_refuses_to_write(self):
        if sys.platform == "win32":
            self.skipTest("teste do caminho não Windows")
        with redirect_stderr(io.StringIO()):
            self.assertEqual(hp.main(["--role", "minimo"]), 2)


if __name__ == "__main__":
    unittest.main()
