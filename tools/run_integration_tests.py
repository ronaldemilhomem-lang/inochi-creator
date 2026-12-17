#!/usr/bin/env python3
"""Q03 integration tests.

First increment (IN01-IN11): actual SDK MeshData, P03 C ABI and SDK serialization.
Second increment (IR01-IR08, tests/integracao/source/rastreio.d): the tracking flow with the
modules that exist, P14 phone receiver -> P13 One Euro filter -> SDK parameters and bindings,
including the real receiver over UDP on 127.0.0.1.
Third increment (IR09-IR12): receiver lifecycle, loss/reconnect, nonfinite inputs and sample order.

Reuses the pinned Q02 build flags and P03 native CMake project, binding and logger.
No new library or production protocol. Later IPC/Session cases remain explicit gaps.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil

import abi_pilot as abi
import run_unit_tests as unit

ROOT = unit.ROOT
CASE_IDS = tuple(f"IN{i:02}" for i in range(1, 12))
TRACKING_IDS = tuple(f"IR{i:02}" for i in range(1, 13))


def suite_failures(suite: dict | None, ids: tuple[str, ...] = CASE_IDS, native: bool = True) -> list[str]:
    if not isinstance(suite, dict) or not isinstance(suite.get("cases"), list):
        return ["missing case report"]
    cases = suite["cases"]
    failures = []
    if suite.get("stage") != "Q03" or (not native and suite.get("increment") != "rastreio"):
        failures.append("wrong integration stage or increment")
    if any(not isinstance(c, dict) or not isinstance(c.get("id"), str) for c in cases):
        return failures + ["invalid integration case or identifier"]
    if len(cases) != len(ids) or {c["id"] for c in cases} != set(ids):
        failures.append("missing or duplicate integration case")
    def zero(value):
        return type(value) is int and value == 0

    if any(c.get("passed") is not True or (native and not zero(c.get("native_live_after"))) for c in cases):
        failures.append("case failure or retained native allocation")
    if (suite.get("result") != "aprovado" or type(suite.get("passed")) is not int
            or suite["passed"] != len(ids) or not zero(suite.get("failed"))):
        failures.append("inconsistent or failing summary")
    return failures


def read_suite(path: Path, report: dict, key: str, ids: tuple[str, ...], native: bool) -> None:
    """Keep the other suite and the overall report available on malformed input."""
    def unique_fields(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise ValueError("duplicate JSON field")
            result[name] = value
        return result

    def invalid_constant(value):
        raise ValueError("invalid numeric constant")

    report[key] = None
    try:
        raw = path.read_bytes()
        report.setdefault("suite_sha256", {})[key] = hashlib.sha256(raw).hexdigest()
        suite = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields, parse_constant=invalid_constant)
    except (OSError, ValueError, RecursionError) as exc:
        report["failures"].append(f"{path.name}: unreadable report ({type(exc).__name__})")
        return
    if isinstance(suite, dict):
        report[key] = suite
    report["failures"].extend(f"{path.name}: {error}" for error in suite_failures(suite, ids, native))


def tracking_command(deps: Path, executable: Path) -> list[str]:
    original = unit.build_command(executable, deps, False)
    sources = {str(p) for p in unit.SOURCES.glob("*.d")}
    return [arg for arg in original if arg not in sources] + [
        f"-I{ROOT / 'tools/p13'}", f"-I{ROOT / 'tools/p14'}",
        "-mscrtlib=msvcrt" if unit.WINDOWS else "-link-defaultlib-shared=false",
        str(ROOT / "tests/integracao/source/rastreio.d")]


def command(deps: Path, executable: Path) -> list[str]:
    original = unit.build_command(executable, deps, False)
    sources = {str(p) for p in unit.SOURCES.glob("*.d")}
    return [arg for arg in original if arg not in sources] + [
        f"-I{ROOT / 'pilotos/p03-abi/d/source'}", "-d-version=IvtPilotoDinamico",
        "-mscrtlib=msvcrt" if unit.WINDOWS else "-link-defaultlib-shared=false",
        str(ROOT / "tests/integracao/source/contratos.d")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-dir", type=Path, default=ROOT / ".deps")
    parser.add_argument("--work", type=Path, default=ROOT / "build/integracao-q03")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/integracao-q03.json")
    parser.add_argument("--prepare-deps", action="store_true")
    args = parser.parse_args(argv)
    if args.work.exists():
        parser.error("use a fresh work directory to preserve previous evidence")
    work = args.work.resolve(); work.mkdir(parents=True)
    deps = args.deps_dir.resolve()
    lock = unit.pinned_deps.load_lock(ROOT / "BASE.lock")
    selected = {dep["name"]: dep for dep in lock["dub_dependencies"]}
    report = {"schema_version": 1, "stage": "Q03", "source_commit": unit.pinned_deps.git(ROOT, "rev-parse", "HEAD"),
              "toolchain": abi.tool_versions(), "dependencies": {}, "steps": {}, "failures": [],
              "gaps": ["Production IPC not implemented: no IPC approval claimed.",
                       "Session/runtime integration awaits runtime selection and real model fixtures.",
                       "No UI, GPU, clean Windows or installation qualification."]}
    for name in unit.PACKAGES:
        if args.prepare_deps:
            unit.pinned_deps.fetch_one(selected[name], deps / name, False)
        commit = unit.pinned_deps.git(deps / name, "rev-parse", "HEAD")
        tree = unit.pinned_deps.git(deps / name, "rev-parse", "HEAD^{tree}")
        if not unit.pinned_deps.checkout_matches(deps / name, selected[name]):
            raise ValueError(f"Dependency differs from BASE.lock: {name}")
        report["dependencies"][name] = {"commit": commit, "tree": tree,
                                        "patches": [p["sha256"] for p in selected[name].get("patches", [])]}
    report["source_sha256"] = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                               for path in ("tests/integracao/source/contratos.d", "tests/integracao/source/rastreio.d",
                                            "tools/p13/ivt_filtros.d", "tools/p14/ivt_celular.d", "BASE.lock")}
    logs = work / "logs"

    def step(name: str, cmd: list[str], **kwargs) -> bool:
        kwargs.setdefault("timeout", 900)
        result = abi.run_logged(cmd, logs / (name + ".log"), **kwargs)
        result.pop("saida", None)
        result["log_sha256"] = hashlib.sha256(Path(result["log"]).read_bytes()).hexdigest()
        report["steps"][name] = result
        if result["codigo_saida"] != 0:
            report["failures"].append(name)
            return False
        return True

    cmake = work / "cmake"
    configure = ["cmake", "-S", str(ROOT / "pilotos/p03-abi/modulo"), "-B", str(cmake)]
    configure += ["-G", "Visual Studio 17 2022", "-A", "x64"] if unit.WINDOWS else ["-DCMAKE_BUILD_TYPE=Release"]
    native_ok = step("configure", configure)
    if native_ok:
        native_ok = step("native-build", ["cmake", "--build", str(cmake), "--config", "Release"])
    executable = work / ("contratos.exe" if unit.WINDOWS else "contratos")
    d_ok = step("d-build", command(deps, executable))
    if native_ok and d_ok:
        modules = work / "módulos ação"; modules.mkdir()
        for stem in ("ivt_piloto", "ivt_piloto_v2", "ivt_piloto_incompleto"):
            source = cmake / "saida" / abi.library_name(stem)
            target = modules / source.name
            shutil.copy2(source, target)
            report.setdefault("native_sha256", {})[stem] = hashlib.sha256(target.read_bytes()).hexdigest()
        result_file = work / "cases.json"
        cmd = [str(executable), "--module", str(modules / abi.library_name("ivt_piloto")),
               "--v2", str(modules / abi.library_name("ivt_piloto_v2")),
               "--incomplete", str(modules / abi.library_name("ivt_piloto_incompleto")), "--report", str(result_file)]
        clean_env = {key: value for key, value in os.environ.items()
                     if key not in ("LD_PRELOAD", "ASAN_OPTIONS", "LSAN_OPTIONS", "UBSAN_OPTIONS")}
        step("run", cmd, cwd=work, env=clean_env, timeout=180)
        read_suite(result_file, report, "suite", CASE_IDS, native=True)
    tracker = work / ("rastreio.exe" if unit.WINDOWS else "rastreio")
    if step("d-build-rastreio", tracking_command(deps, tracker)):
        tracking_file = work / "rastreio.json"
        step("run-rastreio", [str(tracker), "--report", str(tracking_file)], cwd=work, timeout=180)
        read_suite(tracking_file, report, "tracking_suite", TRACKING_IDS, native=False)
    report["result"] = "reprovado" if report["failures"] else "aprovado_no_escopo_atual"
    report["stage_complete"] = False
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "failures": report["failures"],
                      "cases": (report.get("suite") or {}).get("passed"),
                      "tracking_cases": (report.get("tracking_suite") or {}).get("passed"), "stage_complete": False}, ensure_ascii=False))
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

