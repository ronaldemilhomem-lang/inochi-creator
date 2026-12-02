#!/usr/bin/env python3
"""Q08 compiler calibration, unchanged Q02 cases and bounded GC observation.

Stdlib only. Exit 0: campaign executed with findings; 1: unexpected failure;
2: incomplete capability. None of these is a certificate of memory safety.
Raw logs are retained. LDC and GCC ASan runtimes use separate processes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import time

import run_unit_tests as unit

ROOT = unit.ROOT
WINDOWS = unit.WINDOWS
CONTROLS = ROOT / "tests/memoria"
POLICY = ROOT / "docs/qualidade/memoria.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def diagnostics(log: str) -> list[str]:
    """Nonzero exit alone is not proof that a sanitizer detected a defect."""
    found = set(re.findall(r"(?:ERROR|SUMMARY): AddressSanitizer: ([\w-]+)", log))
    if "ERROR: LeakSanitizer: detected memory leaks" in log:
        found.add("leak")
    if "runtime error:" in log:
        found.add("undefined-behavior")
    if "AddressSanitizer:DEADLYSIGNAL" in log and not found:
        found.add("unsymbolized-signal")
    return sorted(found)


def lsan_unavailable(log: str) -> bool:
    return "LeakSanitizer has encountered a fatal error" in log


def positive_control(step: dict, expected: str) -> bool:
    return (not step.get("timeout") and not step.get("lsan_unavailable")
            and step["exit"] != 0 and expected in step["diagnostics"])


def classify(case: str, kinds: list[str], log: str, policy: dict) -> list[dict]:
    rows = []
    for kind in kinds:
        match = next((rule for rule in policy["known_diagnostics"] if rule["case"] == case
                      and rule["kind"] == kind and all(s in log for s in rule["stack_contains"])), None)
        rows.append({"case": case, "kind": kind, "known": match is not None,
                     "finding": match["finding"] if match else None})
    return rows


# Sonda da hipótese llvm-project 215376 (relançar fora de catch cai com UAR "runtime").
# CI 46970703063: com "never" o controle ainda cai (0xC0000409) e mais casos ISO falham,
# então o modo não foi adotado; a sonda continua na comparação como evidência.
UAR_NEVER = "--fsanitize-address-use-after-return=never"
NO_DYNAMIC_ALLOCA = "--asan-stack-dynamic-alloca=false"
NO_STACK = "--asan-stack=false"
# Q08-WIN-ASAN-EH-01. Controle de relançamento no Windows (CI 46970703063 e 46978656693):
# cai com ASan em todas as formas de instrumentar a pilha (padrão, UAR=never, frame estático,
# frame estático com alinhamento 16); passa só sem instrumentação de pilha. No Windows o ASan
# fica com heap, use-after-free e globais; estouro de pilha é verificado no Linux.
WINDOWS_STACK_LIMIT = (
    "Windows D ASan runs with " + NO_STACK + ": with any stack instrumentation, rethrowing a D exception "
    "from a catch handler crashes under LDC 1.40.0 ASan on Windows (Q08-WIN-ASAN-EH-01). Heap overflow, "
    "use-after-free and globals stay checked on Windows; stack-buffer-overflow is checked on Linux only.")


def d_sanitizer_flags(windows: bool) -> tuple[str, ...]:
    """Flags D com ASan. Windows: layout de frame padrão do SEH e pilha não instrumentada (ver limite)."""
    if windows:
        return ("-g", "-fsanitize=address", NO_STACK)
    return ("-g", "--frame-pointer=all", "-fsanitize=address")


def outcome(code: int | None) -> str:
    return "concluiu" if code == 0 else "recusou" if code == 3 else "derrubou"


def environment(leaks: bool = False) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in ("LD_PRELOAD", "ASAN_OPTIONS", "LSAN_OPTIONS", "UBSAN_OPTIONS")}
    env.update(ASAN_OPTIONS=f"detect_leaks={int(leaks)}:abort_on_error=0:exitcode=86:symbolize=1:allow_addr2line=1",
               LSAN_OPTIONS="exitcode=87:print_suppressions=1", LIBGL_ALWAYS_SOFTWARE="1",
               UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1")
    return env


def source_hashes() -> dict:
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(unit.SOURCES.glob("*.d"))}


class Campaign:
    def __init__(self, work: Path):
        self.work = work
        self.steps: dict[str, dict] = {}

    def run(self, name: str, command: list[str], *, env: dict | None = None,
            timeout: int = 180) -> tuple[dict, str]:
        folder = self.work / name
        folder.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        expired = False
        try:
            result = subprocess.run(command, cwd=folder, env=env, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace", timeout=timeout)
            code, log = result.returncode, result.stdout + result.stderr
        except subprocess.TimeoutExpired as error:
            code, expired = None, True
            log = "\n".join(p.decode("utf-8", "replace") if isinstance(p, bytes) else p
                            for p in (error.stdout or "", error.stderr or ""))
        except OSError as error:
            code, log = 127, str(error)
        target = folder / "output.log"
        target.write_text(log, encoding="utf-8")
        step = {"command": command, "exit": code, "timeout": expired,
                "seconds": round(time.monotonic() - start, 3), "log": target.relative_to(self.work).as_posix(),
                "log_sha256": digest(target), "diagnostics": diagnostics(log),
                "lsan_unavailable": lsan_unavailable(log)}
        self.steps[name] = step
        (self.work / "steps.json").write_text(json.dumps(self.steps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return step, log


def run_campaign(args: argparse.Namespace) -> dict:
    work = args.work.resolve()
    work.mkdir(parents=True)
    campaign = Campaign(work)
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    report = {"schema_version": 1, "stage": "Q08", "platform": platform.platform(),
              "source_commit": unit.pinned_deps.git(ROOT, "rev-parse", "HEAD"),
              "policy_sha256": digest(POLICY), "base_lock_sha256": digest(ROOT / "BASE.lock"),
              "source_sha256": source_hashes(), "failures": [], "incomplete": [], "findings": [],
              "capabilities": {}, "memory_clean": False, "leak_absence_proven": False,
              "steps": campaign.steps, "limits": policy["limits"]}
    failures, incomplete = report["failures"], report["incomplete"]
    lock = unit.pinned_deps.load_lock(ROOT / "BASE.lock")
    deps = {dep["name"]: dep for dep in lock["dub_dependencies"]}
    deps_dir = args.deps_dir.resolve()
    report["dependencies"] = {}
    for name in unit.PACKAGES:
        if args.prepare_deps:
            unit.pinned_deps.fetch_one(deps[name], deps_dir / name, False)
        actual = unit.pinned_deps.git(deps_dir / name, "rev-parse", "HEAD")
        tree = unit.pinned_deps.git(deps_dir / name, "rev-parse", "HEAD^{tree}")
        if not unit.pinned_deps.checkout_matches(deps_dir / name, deps[name]):
            raise ValueError(f"Dependency differs from BASE.lock: {name}")
        report["dependencies"][name] = {"commit": actual, "tree": tree,
                                        "patches": [p["sha256"] for p in deps[name].get("patches", [])]}
    report["sdk_commit"] = deps["inochi2d"]["commit"]
    campaign.run("ldc-version", ["ldc2", "--version"])
    if not WINDOWS:
        campaign.run("cpp-version", ["g++", "--version"])
    no_gl = WINDOWS or args.sem_gl
    report["sem_gl"] = no_gl
    suffix = ".exe" if WINDOWS else ""
    env = environment()
    corpus = work / "corpus"
    unit.q01_fixtures.main(["generate", "--output", str(corpus)])

    baseline_exe = work / ("unidade" + suffix)
    built, _ = campaign.run("baseline-build", unit.build_command(baseline_exe, deps_dir, False), timeout=900)
    if built["exit"] != 0:
        failures.append("baseline build")
        return report
    target = work / "baseline-run/suite.json"
    baseline, _ = campaign.run("baseline-run", [str(baseline_exe), "--relatorio", str(target),
        "--corpus", str(corpus)] + (["--sem-gl"] if no_gl else []), env=env, timeout=900)
    suite = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
    report["baseline"] = suite
    if baseline["exit"] != 0 or suite.get("resultado") != "aprovado":
        failures.append("Q02 baseline suite")
        return report

    d_control = work / ("d-controls" + suffix)
    sanitizer_flags = d_sanitizer_flags(WINDOWS)
    report["sanitizer_d_flags"] = list(sanitizer_flags)
    if WINDOWS:
        report["limits"].append(WINDOWS_STACK_LIMIT)
    built, _ = campaign.run("d-address-build", ["ldc2", "-release", "-O", *sanitizer_flags,
        str(CONTROLS / "controles.d"), f"-of={d_control}"])
    if WINDOWS:
        report["exception_flag_comparison"] = {}
        # Q08-WIN-ASAN-EH-01: o mesmo controle de relançamento sob cada forma de instrumentar a pilha.
        asan = ("-g", "-fsanitize=address")
        for label, flags in (("plain-default", ("-g",)), ("plain-frame-all", ("-g", "--frame-pointer=all")),
                             ("asan-frame-all", ("-g", "--frame-pointer=all", "-fsanitize=address")),
                             ("asan-uar-runtime", asan),
                             ("asan-uar-never", (*asan, UAR_NEVER)),
                             ("asan-static-frame", (*asan, NO_DYNAMIC_ALLOCA)),
                             ("asan-static-frame-uar-never", (*asan, NO_DYNAMIC_ALLOCA, UAR_NEVER)),
                             ("asan-static-frame-align16", (*asan, NO_DYNAMIC_ALLOCA, "--asan-realign-stack=16")),
                             ("asan-no-stack", (*asan, "--asan-stack=false"))):
            probe = work / ("probe-" + label + suffix)
            compiled, _ = campaign.run(f"{label}-build", ["ldc2", "-release", "-O", *flags,
                str(CONTROLS / "controles.d"), f"-of={probe}"])
            if compiled["exit"] == 0:
                step, _ = campaign.run(f"{label}-rethrow", [str(probe), "exception-rethrow"], env=env)
                report["exception_flag_comparison"][label] = {"flags": list(flags), "exit": step["exit"], "diagnostics": step["diagnostics"]}
    report["capabilities"]["d_address_compiles"] = built["exit"] == 0
    if built["exit"] != 0:
        (incomplete if WINDOWS else failures).append("LDC ASan unavailable; inspect d-address-build/output.log")
    else:
        # Sem instrumentação de pilha (Windows), o estouro de pilha vira lacuna medida, como o gc-boundary.
        stack_expected = None if NO_STACK in sanitizer_flags else "stack-buffer-overflow"
        for mode, expected in (("clean", None), ("overflow", "heap-buffer-overflow"),
                               ("uaf", "heap-use-after-free"), ("stack-overflow", stack_expected),
                               ("gc-boundary", None)):
            step, _ = campaign.run(f"d-address-{mode}", [str(d_control), mode], env=env)
            if mode == "clean" and (step["exit"] != 0 or step["diagnostics"]):
                failures.append("D ASan negative control")
            elif expected and not positive_control(step, expected):
                failures.append(f"D ASan positive control {mode}")
            elif mode == "gc-boundary":
                report["capabilities"]["gc_suballocation_overflow_detected"] = bool(step["diagnostics"])
            elif mode == "stack-overflow":
                report["capabilities"]["stack_buffer_overflow_detected"] = "stack-buffer-overflow" in step["diagnostics"]
        for mode in ("exception", "exception-rethrow"):
            eh, _ = campaign.run(f"d-address-{mode}", [str(d_control), mode], env=env)
            valid = eh["exit"] == 0 and not eh["diagnostics"]
            report["capabilities"][f"d_address_{mode}_works"] = valid
            if not valid:
                incomplete.append(f"D {mode} control fails under ASan (separate from product behavior)")
        clean, text_a = campaign.run("d-leak-clean", [str(d_control), "clean"], env=environment(True))
        leak, text_b = campaign.run("d-leak-positive", [str(d_control), "leak"], env=environment(True))
        lsan = clean["exit"] == 0 and not clean["diagnostics"] and positive_control(leak, "leak")
        report["capabilities"].update(d_leak_calibrated=lsan, lsan_runtime_fatal=lsan_unavailable(text_a + text_b))
        unsupported = WINDOWS and "detect_leaks is not supported on this platform" in text_a + text_b
        report["capabilities"]["d_leak_unsupported_on_platform"] = unsupported
        if unsupported:
            report["limits"].append("Windows LSan: runtime explicitly rejects detect_leaks; leak checking is covered on Linux, not certified on Windows.")
        elif not lsan:
            incomplete.append("LSan uncalibrated: clean/17-byte leak control did not establish support")

        asan_exe = work / ("unidade-asan" + suffix)
        built, _ = campaign.run("sdk-address-build", unit.build_command(asan_exe, deps_dir, False,
            extra_flags=sanitizer_flags), timeout=900)
        if built["exit"] != 0:
            failures.append("SDK ASan build")
        else:
            report["sdk_asan_executable_sha256"] = digest(asan_exe)
            active = {c["id"] for c in suite["casos"]}
            report["instrumented_cases"] = []
            # A failing Windows case must not prevent the remaining cases from running.
            prefixes = sorted(c for c in active if not c.startswith("ISO-")) if WINDOWS else ("GEO-", "NOS-", "PAR-", "FIS-", "SER-", "GL-")
            for prefix in prefixes:
                expected = {case for case in active if case.startswith(prefix)}
                if not expected:
                    continue
                target = work / f"sdk-{prefix}/suite.json"
                command = [str(asan_exe), "--filtro", prefix, "--corpus", str(corpus)]
                step, log = campaign.run(f"sdk-{prefix}", command + ["--relatorio", str(target)]
                    + (["--sem-gl"] if no_gl else []), env=env)
                parsed = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
                observed = {c["id"] for c in parsed.get("casos", [])}
                report["instrumented_cases"] += sorted(observed)
                report["findings"] += classify(prefix, step["diagnostics"], log, policy)
                if step["exit"] != 0 or parsed.get("resultado") != "aprovado" or observed != expected:
                    failures.append(f"SDK case group {prefix}")
                if lsan and not prefix.startswith("GL-"):
                    leak_step, leak_log = campaign.run(f"sdk-leaks-{prefix}", command + ["--sem-gl"], env=environment(True))
                    report["findings"] += classify(prefix, leak_step["diagnostics"], leak_log, policy)
                    if leak_step["exit"] != 0 or leak_step["lsan_unavailable"]:
                        failures.append(f"SDK leak check {prefix}")
            for case in suite["casos"]:
                case_id = case["id"]
                if not case_id.startswith("ISO-"):
                    continue
                step, log = campaign.run(f"sdk-{case_id}", [str(asan_exe), "--caso-isolado", case_id,
                    "--corpus", str(corpus)] + (["--sem-gl"] if no_gl else []), env=env)
                rows = classify(case_id, step["diagnostics"], log, policy)
                report["findings"] += rows
                report["instrumented_cases"].append(case_id)
                if step["timeout"] or step["lsan_unavailable"]:
                    failures.append(f"SDK isolated case {case_id}")
                elif not rows and f"| {outcome(step['exit'])} (" not in case["observacao"]:
                    failures.append(f"SDK isolated outcome changed {case_id}")
            if set(report["instrumented_cases"]) != active:
                failures.append("ASan case inventory differs from Q02")

    ub, _ = campaign.run("d-undefined-probe", ["ldc2", "-fsanitize=undefined", "-c", str(CONTROLS / "controles.d")])
    report["capabilities"]["d_undefined_compiles"] = ub["exit"] == 0

    # Address and undefined controls are separate: UBSan object-size must not mask ASan's report.
    cpp = work / ("cpp-controls" + suffix)
    if WINDOWS:
        command = ["cl", "/nologo", "/EHsc", "/O2", "/Zi", "/fsanitize=address",
                   str(CONTROLS / "controles.cpp"), f"/Fe:{cpp}", "/link", "/INCREMENTAL:NO"]
        compiler = shutil.which("cl")
        runtime = Path(compiler).parent / "clang_rt.asan_dynamic-x86_64.dll" if compiler else None
        if runtime and runtime.is_file():
            shutil.copy2(runtime, work)
            report["cpp_asan_runtime"] = {"source": str(runtime), "sha256": digest(runtime), "test_only": True}
    else:
        command = ["g++", "-O1", "-g", "-fno-omit-frame-pointer", "-fsanitize=address",
                   str(CONTROLS / "controles.cpp"), "-o", str(cpp)]
    built, _ = campaign.run("cpp-address-build", command)
    if built["exit"] != 0:
        failures.append("C++ ASan calibration build")
    else:
        for mode, expected in (("clean", None), ("overflow", "heap-buffer-overflow"), ("uaf", "heap-use-after-free")):
            step, _ = campaign.run(f"cpp-{mode}", [str(cpp), mode], env=env)
            if expected and not positive_control(step, expected):
                failures.append(f"C++ positive control {mode}")
            elif not expected and (step["exit"] != 0 or step["diagnostics"]):
                failures.append("C++ ASan negative control")
    if not WINDOWS:
        ub_exe = work / "cpp-undefined-control"
        built, _ = campaign.run("cpp-undefined-build", ["g++", "-O1", "-g", "-fsanitize=undefined",
            "-fno-sanitize-recover=undefined", str(CONTROLS / "controles.cpp"), "-o", str(ub_exe)])
        if built["exit"] != 0:
            failures.append("C++ UBSan calibration build")
        else:
            step, _ = campaign.run("cpp-undefined", [str(ub_exe), "undefined"], env=env)
            if not positive_control(step, "undefined-behavior"):
                failures.append("C++ UBSan positive control")

    profile = work / ("perfil-sdk" + suffix)
    command = unit.build_command(profile, deps_dir, False)
    command = [arg for arg in command if arg not in {str(p) for p in unit.SOURCES.glob("*.d")}]
    built, _ = campaign.run("profile-build", command + [str(CONTROLS / "perfil_sdk.d")], timeout=900)
    if built["exit"] != 0:
        failures.append("GC profile build")
    else:
        step, log = campaign.run("profile-run", [str(profile)], env=dict(env, DRT_GCOPT="profile:1"))
        match = re.search(r"^Q08_PROFILE=(.+)$", log, re.MULTILINE)
        if step["exit"] != 0 or not match:
            failures.append("GC profile execution")
        else:
            report["gc_profile"] = json.loads(match[1])
    if source_hashes() != report["source_sha256"]:
        failures.append("Q02 sources changed during campaign")
    if any(not row["known"] for row in report["findings"]):
        failures.append("untriaged sanitizer diagnostic (retain raw log)")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-dir", type=Path, default=ROOT / ".deps")
    parser.add_argument("--work", type=Path, default=ROOT / "build/memoria-q08")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/memoria-q08.json")
    parser.add_argument("--prepare-deps", action="store_true")
    parser.add_argument("--sem-gl", action="store_true")
    args = parser.parse_args(argv)
    if args.work.exists():
        parser.error("work directory already exists: select a fresh directory to preserve previous evidence")
    report = run_campaign(args)
    code = 1 if report["failures"] else 2 if report["incomplete"] else 0
    report["result"] = "reprovado" if code == 1 else "incompleto" if code == 2 else "executado_com_achados"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("result", "failures", "incomplete", "capabilities", "findings", "memory_clean")}, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
