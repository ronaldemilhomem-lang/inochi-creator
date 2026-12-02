"""Q08: characterization, a crash and broken runtimes are not proof of detection."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import run_memory_checks as memory


class MemoryChecks(unittest.TestCase):
    def test_failure_without_diagnostic_is_not_positive_control(self):
        self.assertFalse(memory.positive_control({"exit": -11, "diagnostics": []}, "heap-buffer-overflow"))

    def test_diagnostic_without_failing_process_is_not_positive_control(self):
        self.assertFalse(memory.positive_control({"exit": 0, "diagnostics": ["heap-use-after-free"]}, "heap-use-after-free"))

    def test_distinct_positive_controls_require_correct_diagnostic(self):
        step = {"exit": 86, "diagnostics": ["heap-use-after-free"]}
        self.assertTrue(memory.positive_control(step, "heap-use-after-free"))
        self.assertFalse(memory.positive_control(step, "heap-buffer-overflow"))

    def test_runtime_fatal_never_calibrates_leak_detection(self):
        log = "LeakSanitizer has encountered a fatal error.\nHINT: LeakSanitizer does not work under ptrace"
        self.assertTrue(memory.lsan_unavailable(log))
        self.assertEqual(memory.diagnostics(log), [])
        self.assertFalse(memory.positive_control({"exit": 87, "diagnostics": ["leak"], "lsan_unavailable": True}, "leak"))

    def test_logical_crash_is_not_automatically_memory_diagnostic(self):
        self.assertEqual(memory.diagnostics("Illegal instruction\nISOLADO=carregado com Stepped"), [])

    def test_reports_are_deduplicated_without_losing_kind(self):
        log = "ERROR: AddressSanitizer: heap-buffer-overflow\nSUMMARY: AddressSanitizer: heap-buffer-overflow"
        self.assertEqual(memory.diagnostics(log), ["heap-buffer-overflow"])
        self.assertEqual(memory.diagnostics("x.cpp:31: runtime error: signed integer overflow"), ["undefined-behavior"])
        self.assertEqual(memory.diagnostics("ERROR: LeakSanitizer: detected memory leaks"), ["leak"])

    def test_unsymbolized_signal_is_not_ignored(self):
        self.assertEqual(memory.diagnostics("AddressSanitizer:DEADLYSIGNAL"), ["unsymbolized-signal"])

    def test_known_case_does_not_allow_other_signatures_or_frames(self):
        policy = json.loads(memory.POLICY.read_text(encoding="utf-8"))
        rows = memory.classify("ISO-03", ["SEGV"], "isolados.d:68", policy)
        self.assertTrue(rows[0]["known"])
        self.assertEqual(rows[0]["finding"], "Q02-GEO-QUAD")
        self.assertFalse(memory.classify("ISO-03", ["heap-buffer-overflow"], "isolados.d:68", policy)[0]["known"])
        self.assertFalse(memory.classify("ISO-03", ["SEGV"], "outro.d:100", policy)[0]["known"])
        self.assertFalse(memory.classify("ISO-04", ["SEGV"], "isolados.d:68", policy)[0]["known"])
        # Q02-SER-LIMITES corrigido no SDK (ADR-007): o SEGV do ISO-09 voltou a ser inesperado.
        self.assertFalse(memory.classify("ISO-09", ["SEGV"], "isolados.d:144", policy)[0]["known"])




    def test_windows_asan_drops_only_stack_instrumentation(self):
        # Q08-WIN-ASAN-EH-01: só sem instrumentação de pilha o relançamento passa (CI 46978656693).
        windows = memory.d_sanitizer_flags(True)
        self.assertEqual(windows, ("-g", "-fsanitize=address", "--asan-stack=false"))
        self.assertNotIn(memory.UAR_NEVER, windows)
        self.assertIn("stack-buffer-overflow is checked on Linux only", memory.WINDOWS_STACK_LIMIT)
        # Linux continua com a pilha instrumentada e o controle positivo de estouro de pilha.
        self.assertEqual(memory.d_sanitizer_flags(False), ("-g", "--frame-pointer=all", "-fsanitize=address"))
        self.assertNotIn(memory.NO_STACK, memory.d_sanitizer_flags(False))
