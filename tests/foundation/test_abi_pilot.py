"""P03: coerência entre cabeçalhos C e ligação D, leitura de exports e tabela de mutações."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import abi_pilot
import abi_pilot_mutations


class ConsistencyTests(unittest.TestCase):
    def test_repository_headers_and_d_binding_agree(self):
        result = abi_pilot.consistency(ROOT)
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(result["funcoes_c"]), 14)
        self.assertEqual(result["funcoes_c"][0], "ivt_piloto_abi_version")
        self.assertGreaterEqual(result["constantes_comparadas"], 20)

    def test_expression_evaluation(self):
        self.assertEqual(abi_pilot.evaluate("(UINT64_C(1) << 20)"), 1 << 20)
        self.assertEqual(abi_pilot.evaluate("1UL << 28"), 1 << 28)
        self.assertEqual(abi_pilot.evaluate("16u"), 16)
        self.assertEqual(abi_pilot.evaluate("8"), 8)
        self.assertIsNone(abi_pilot.evaluate("IVT_VERSION_MAKE(1, 0)"))
        self.assertIsNone(abi_pilot.evaluate("__cdecl"))

    def copy_sources(self) -> Path:
        temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temp)
        for relative in (abi_pilot.ABI_HEADER, abi_pilot.MODULE_HEADER, abi_pilot.D_TYPES, abi_pilot.D_PROTOTYPES):
            (temp / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, temp / relative)
        return temp

    def test_divergent_constant_is_reported(self):
        temp = self.copy_sources()
        types = temp / abi_pilot.D_TYPES
        text = types.read_text(encoding="utf-8")
        types.write_text(text.replace("IVT_ERR_BUSY = 7", "IVT_ERR_BUSY = 9"), encoding="utf-8")
        result = abi_pilot.consistency(temp)
        self.assertFalse(result["ok"])
        self.assertEqual(result["divergentes"], ["IVT_ERR_BUSY: C=7 D=9"])

    def test_missing_constant_and_function_are_reported(self):
        temp = self.copy_sources()
        types = temp / abi_pilot.D_TYPES
        types.write_text(types.read_text(encoding="utf-8").replace("    IVT_ERR_INTERNAL = 8,\n", ""),
                         encoding="utf-8")
        prototypes = temp / abi_pilot.D_PROTOTYPES
        text = prototypes.read_text(encoding="utf-8")
        prototypes.write_text(text.replace("ivt_status ivt_piloto_cancel(ivt_piloto* handle);\n", ""),
                              encoding="utf-8")
        result = abi_pilot.consistency(temp)
        self.assertFalse(result["ok"])
        self.assertIn("IVT_ERR_INTERNAL", result["ausentes_em_d"])
        self.assertFalse(result["funcoes_iguais"])


class ExportParsingTests(unittest.TestCase):
    def test_nm(self):
        output = ("0000000000011e20 T ivt_piloto_abi_version\n"
                  "                 U memcpy@GLIBC_2.14\n"
                  "0000000000012000 T ivt_piloto_create@@VERS_1\n"
                  "0000000000013000 W _ZNSt6vectorIfSaIfEE14_M_fill_assignEmRKf\n")
        self.assertEqual(abi_pilot.parse_nm(output), [
            "_ZNSt6vectorIfSaIfEE14_M_fill_assignEmRKf", "ivt_piloto_abi_version", "ivt_piloto_create"])

    def test_dumpbin(self):
        exports = ("    ordinal hint RVA      name\n\n"
                   "          1    0 00001010 ivt_piloto_abi_version\n"
                   "          2    1 00001A20 ivt_piloto_buffer_count\n\n  Summary\n")
        self.assertEqual(abi_pilot.parse_dumpbin_exports(exports),
                         ["ivt_piloto_abi_version", "ivt_piloto_buffer_count"])
        dependents = "  Image has the following dependencies:\n\n    KERNEL32.dll\n\n  Summary\n"
        self.assertEqual(abi_pilot.parse_dumpbin_dependents(dependents), ["KERNEL32.dll"])


class MutationTableTests(unittest.TestCase):
    def test_each_mutation_matches_exactly_once(self):
        ids = [m["id"] for m in abi_pilot_mutations.MUTATIONS]
        self.assertEqual(len(ids), len(set(ids)))
        for mutation in abi_pilot_mutations.MUTATIONS:
            text = (ROOT / "pilotos/p03-abi" / mutation["arquivo"]).read_text(encoding="utf-8")
            self.assertEqual(text.count(mutation["de"]), 1, mutation["id"])
            self.assertIn(mutation["modo"], {"estatico", "dinamico"})

    def test_lsan_suppression_is_limited_to_bindbc(self):
        lines = [l for l in (ROOT / "pilotos/p03-abi/lsan.supp").read_text(encoding="utf-8").splitlines()
                 if l and not l.startswith("#")]
        self.assertEqual(lines, ["leak:_D6bindbc6loader9sharedlib6addErr"])


if __name__ == "__main__":
    unittest.main()
