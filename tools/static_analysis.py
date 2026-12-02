#!/usr/bin/env python3
"""Q07 compiler diagnostics and C++ static analyzers; no production dependency.

LDC checks real DUB targets without executing hooks, generating objects or linking.
Clang (Linux) / MSVC (Windows) analyze the existing C ABI pilot and C header.
Positive controls must produce a specific diagnostic; exit zero alone cannot pass.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
from urllib.parse import unquote, urlsplit

import abi_pilot
import pinned_deps
import run_unit_tests as unit
import run_integration_tests as integration

ROOT = unit.ROOT
POLICY = ROOT / "docs/qualidade/analise-estatica.json"
CONTROLS = ROOT / "tests/estatica"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_path(value: str, root: Path = ROOT) -> str:
    if value.startswith("file:"):
        value = unquote(urlsplit(value).path)
        if re.match(r"^/[A-Za-z]:/", value):
            value = value[1:]
    value = value.replace("\\", "/")
    base = str(root).replace("\\", "/").rstrip("/") + "/"
    if value.casefold().startswith(base.casefold()):
        value = value[len(base):]
    return value.removeprefix("./")


def d_diagnostics(log: str, root: Path = ROOT) -> tuple[list[dict], list[str]]:
    rows, unknown = [], []
    for line in log.splitlines():
        match = re.match(r"^(.+?\.di?)\((\d+)(?:,\d+)?\): (Warning|Deprecation|Error): (.*)$", line)
        if match:
            rows.append({"file": normalize_path(match[1], root), "line": int(match[2]),
                         "kind": match[3], "message": match[4]})
        elif re.search(r"(?:Warning|Deprecation|Error):", line):
            unknown.append(line)
    return rows, unknown


def review_d(rows: list[dict], policy: dict, root: Path = ROOT) -> list[dict]:
    """Exact, hash-bound, count-limited exceptions; no wildcard or automatic refresh."""
    reviewed = []
    counts = Counter((r["file"], r["line"], r["kind"], r["message"]) for r in rows)
    for row in rows:
        key = (row["file"], row["line"], row["kind"], row["message"])
        rule = next((r for r in policy["d_known"] if all(row[k] == r[k] for k in ("file", "line", "kind", "message"))), None)
        path = root / row["file"]
        known = bool(rule and path.is_file() and sha(path) == rule["sha256"] and counts[key] <= rule["max_per_target"])
        reviewed.append({**row, "reviewed": known, "finding": rule["finding"] if known else None})
    return reviewed


def plist_diagnostics(path: Path, root: Path = ROOT) -> list[dict]:
    data = plistlib.loads(path.read_bytes())
    rows = []
    for item in data["diagnostics"]:
        location = item.get("location", {})
        files = data.get("files", [])
        index = location.get("file")
        rows.append({"rule": item.get("check_name", item.get("type", "unknown")),
                     "file": normalize_path(files[index], root) if index is not None else "",
                     "line": location.get("line"), "message": item.get("description", "")})
    return rows


def sarif_diagnostics(path: Path, root: Path = ROOT) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = []
    for run in data["runs"]:
        for item in run.get("results", []):
            location = (item.get("locations") or [{}])[0].get("physicalLocation", {})
            rows.append({"rule": item.get("ruleId", "unknown"),
                         "file": normalize_path(location.get("artifactLocation", {}).get("uri", ""), root),
                         "line": location.get("region", {}).get("startLine"),
                         "message": item.get("message", {}).get("text", "")})
    return rows


def dub_commands(description: dict) -> list[tuple[str, list[str], list[str]]]:
    """Use DUB's resolved per-target settings, not a hand-maintained dependency list."""
    commands = []
    for target in description["targets"]:
        settings = target["buildSettings"]
        sources = sorted({p for p in settings["sourceFiles"] + settings.get("injectSourceFiles", [])
                          if p.endswith(".d")})
        if not sources:
            continue
        flags = settings["dflags"]
        # DUB describes settings, not compiler commands. Output/linking flags have no
        # place in this frontend-only invocation; reject rather than guess if introduced.
        if any(f.startswith(("-of", "-od", "-L", "-run", "-lib")) for f in flags):
            raise ValueError("DUB target contains unexpected output/link flag")
        command = ["ldc2", "-c", "-o-", "-wi", "-dw", "-release", *flags]
        if "betterC" in settings.get("options", []):
            command.append("-betterC")
        command += [f"-I{p}" for p in settings["importPaths"]]
        command += [f"-J{p}" for p in settings["stringImportPaths"]]
        command += [f"-d-version={v}" for v in settings["versions"]]
        command += [f"-d-debug={v}" for v in settings["debugVersions"]]
        command += sources
        commands.append((target["rootPackage"], command, sources))
    return commands


def skipped_target_reasons(verbose_log: str) -> list[str]:
    """DUB 1.39 engole a exceção ao montar os targets e só a mostra com -v."""
    return [line.strip() for line in verbose_log.splitlines()
            if "Skipping targets description" in line][:5]


def describe_summary(description: dict) -> dict:
    """Resumo do describe para o relatório: quantos targets e quantas fontes D cada um tem."""
    targets = description.get("targets") or []
    return {"root": description.get("rootPackage"), "configuration": description.get("configuration"),
            "packages": len(description.get("packages") or []), "targets": len(targets),
            "d_sources": {t.get("rootPackage", "?"): sum(1 for p in t.get("buildSettings", {}).get("sourceFiles", [])
                                                         if p.endswith(".d")) for t in targets}}


def native_command(compiler: str, source: Path, result: Path, *, positive: bool = False,
                   defines: tuple[str, ...] = (), language: str = "c++", strict: bool = True) -> list[str]:
    include = (ROOT / "native/include", ROOT / "pilotos/p03-abi/modulo/include")
    macros = (*defines, *(("Q07_POSITIVE",) if positive else ()))
    if unit.WINDOWS:
        return [compiler, "/nologo", "/c", "/W4", *(["/WX"] if strict else []), "/utf-8", "/analyze", "/analyze:external-",
                "/external:env:INCLUDE", "/analyze:log:format:sarif", "/analyze:log:compilerwarnings",
                "/analyze:log", str(result), f"/Fo{result.with_suffix('.obj')}",
                *( ["/EHsc", "/std:c++17", "/permissive-", "/MT"] if language == "c++" else ["/std:c11"]),
                *[f"/I{p}" for p in include], *[f"/D{d}" for d in macros], str(source)]
    return [compiler, "--analyze", "-Xanalyzer", "-analyzer-output=plist", "-x", language, "-std=c++17" if language == "c++" else "-std=c11",
            *(["-Werror"] if strict else []),
            "-Wall", "-Wextra", "-Wpedantic", "-Wshadow", *[f"-I{p}" for p in include],
            *[f"-D{d}" for d in macros], "-o", str(result), str(source)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "build/estatica-q07")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/estatica-q07.json")
    parser.add_argument("--prepare-deps", action="store_true")
    parser.add_argument("--sdk-only", action="store_true", help="Local diagnostic only; incomplete, never approves Q07")
    args = parser.parse_args(argv)
    if args.work.exists():
        parser.error("use a fresh work directory to preserve previous evidence")
    work = args.work.resolve(); work.mkdir(parents=True)
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    lock = pinned_deps.load_lock(ROOT / "BASE.lock")
    deps = ROOT / ".deps"
    dub_home = work / "dub-home"
    environment = {k: v for k, v in os.environ.items() if k not in ("DFLAGS", "LD_PRELOAD", "ASAN_OPTIONS", "LSAN_OPTIONS", "UBSAN_OPTIONS")}
    environment.update(DUB_HOME=str(dub_home), NO_COLOR="1")
    if args.prepare_deps:
        for dependency in lock["dub_dependencies"]:
            pinned_deps.fetch_one(dependency, deps / dependency["name"], False)
    report = {"schema_version": 1, "stage": "Q07", "source_commit": pinned_deps.git(ROOT, "rev-parse", "HEAD"),
              "tools": abi_pilot.tool_versions(), "policy_sha256": sha(POLICY), "steps": {}, "d_targets": [],
              "cpp_targets": [], "controls": {}, "failures": [], "incomplete": [], "application_executed": False,
              "limits": policy["limits"], "dependencies": {}}
    failures, incomplete = report["failures"], report["incomplete"]
    own_d = {p.relative_to(ROOT).as_posix(): sha(p) for folder in ("source", "pilotos", "tests")
             for p in (ROOT / folder).rglob("*.d")}
    report["own_d_sha256"] = own_d
    selected = lock["dub_dependencies"] if not args.sdk_only else [d for d in lock["dub_dependencies"] if d["name"] in unit.PACKAGES]
    for dependency in selected:
        base = deps / dependency["name"]
        commit = pinned_deps.git(base, "rev-parse", "HEAD")
        if commit != dependency["commit"] or pinned_deps.git(base, "diff", "--name-only", "HEAD"):
            raise ValueError(f"Dependency differs from BASE.lock: {dependency['name']}")
        report["dependencies"][dependency["name"]] = commit

    def run(name: str, cmd: list[str], *, cwd: Path = ROOT) -> tuple[dict, str]:
        log = work / (name + ".log")
        try:
            item = abi_pilot.run_logged(cmd, log, cwd=cwd, env=environment, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as error:
            log.write_text(str(error), encoding="utf-8")
            item = {"codigo_saida": None, "comando": cmd, "log": str(log), "saida": str(error)}
        text = item.pop("saida")
        item["log_sha256"] = sha(log)
        report["steps"][name] = item
        return item, text

    # D clean + positive diagnostics, and proof that the same finding is rejected.
    for name, flags in (("clean", []), ("positive", ["-d-version=Q07Positive"]),
                        ("strict", ["-d-version=Q07Positive", "-de"])):
        step, text = run("d-control-" + name, ["ldc2", "-c", "-o-", "-wi", "-dw", *flags, str(CONTROLS / "controle.d")])
        rows, unknown = d_diagnostics(text)
        detected = any(r["kind"] == "Deprecation" and "Q07 controlled deprecation" in r["message"] for r in rows)
        valid = (step["codigo_saida"] == 0 and not rows and not unknown) if name == "clean" else detected and not unknown
        if name == "strict":
            valid = valid and step["codigo_saida"] not in (None, 0)
        elif name == "positive":
            valid = valid and step["codigo_saida"] == 0 and any(not r["reviewed"] for r in review_d(rows, policy))
        report["controls"]["d_" + name] = valid
        if not valid: failures.append("D calibration " + name)

    def check_d(name: str, cmd: list[str], sources: list[str]) -> None:
        step, log = run(name, cmd)
        rows, unknown = d_diagnostics(log)
        reviewed = review_d(rows, policy)
        report["d_targets"].append({"id": name, "sources": [normalize_path(p) for p in sources],
                                     "diagnostics": reviewed, "unparsed": unknown, "exit": step["codigo_saida"]})
        if step["codigo_saida"] != 0 or unknown or any(not r["reviewed"] for r in reviewed):
            failures.append(name)

    if args.sdk_only:
        incomplete.append("Creator description/targets omitted by --sdk-only")
    else:
        pinned_deps.register_tools(lock["dub_dependencies"], deps, dub_home)
    configs = [(ROOT / "pilotos/p03-abi/d", "dinamico"), (ROOT / "pilotos/p03-abi/d", "estatico")]
    if not args.sdk_only:
        configs.insert(0, (ROOT, "win32-full" if unit.WINDOWS else "linux-full"))
    # win32-full lista build-aux\windows\inochi-creator.res como fonte. O build A04 gera o
    # .res com rc.exe antes do DUB; sem o arquivo, o describe sai 0 sem nenhum target.
    resource = ROOT / "build-aux/windows/inochi-creator.res"
    created_resource = False
    if unit.WINDOWS and not args.sdk_only and not resource.exists():
        step, _ = run("rc-resource", ["rc.exe", "/v", "build-aux\\windows\\inochi-creator.rc"])
        created_resource = resource.is_file()
        if step["codigo_saida"] != 0 or not created_resource:
            failures.append("Windows resource (rc.exe)")
    for index, (base, config) in enumerate(configs):
        describe = ["dub", "describe", "--root", str(base), "--skip-registry=all",
                    "--compiler=ldc2", "--arch=x86_64", "--build=release", "--config=" + config]
        step, text = run(f"describe-{index}", describe)
        if step["codigo_saida"] != 0:
            failures.append("DUB describe " + config); continue
        description = json.loads(text)
        (work / f"describe-{index}.json").write_text(json.dumps(description, indent=2) + "\n", encoding="utf-8")
        commands = dub_commands(description)
        report.setdefault("describe_summary", {})[config] = describe_summary(description)
        if not commands:
            # Saída 0 sem targets não é aprovação: registrar o motivo que o DUB omitiu.
            _, verbose = run(f"describe-{index}-verbose", describe + ["-v"])
            report.setdefault("describe_without_targets", {})[config] = {
                "reasons": skipped_target_reasons(verbose),
                "verbose_tail": [l.strip() for l in verbose.splitlines() if l.strip()][-15:]}
            failures.append("DUB describe without D targets " + config)
        for target_index, (name, cmd, sources) in enumerate(commands):
            check_d(f"dub-{index}-{target_index}-{name.replace(':', '_')}", cmd, sources)
    if created_resource:
        resource.unlink()  # o .res é gerado (ignorado pelo Git); não deixar o checkout alterado

    def frontend(command: list[str]) -> list[str]:
        return [p for p in command if not p.startswith("-of=")] + ["-c", "-o-", "-wi", "-dw"]

    check_d("q02", frontend(unit.build_command(work / "unused", deps, False)), [str(p) for p in unit.SOURCES.glob("*.d")])
    check_d("q03", frontend(integration.command(deps, work / "unused")), [str(ROOT / "tests/integracao/source/contratos.d")])
    q08_command = unit.build_command(work / "unused", deps, False)
    q08_command = [p for p in q08_command if p not in {str(f) for f in unit.SOURCES.glob("*.d")}]
    check_d("q08-profile", frontend(q08_command + [str(ROOT / "tests/memoria/perfil_sdk.d")]), [str(ROOT / "tests/memoria/perfil_sdk.d")])
    check_d("q08-controls", ["ldc2", "-c", "-o-", "-wi", "-dw", str(ROOT / "tests/memoria/controles.d")], [str(ROOT / "tests/memoria/controles.d")])
    inspector = ROOT / "tests/fixtures/q01/inspect_model.d"
    report["platform_exclusions"] = []
    if unit.WINDOWS:
        report["platform_exclusions"].append({"file": normalize_path(str(inspector)), "reason": "Existing Q01 EGL host is Linux-only"})
    else:
        check_d("q01-inspector", frontend([a for a in q08_command if a not in ("-release", "-O")] + [str(inspector)]), [str(inspector)])

    analysed = {source for target in report["d_targets"] for source in target["sources"]}
    excluded = {entry["file"] for entry in report["platform_exclusions"]} | {"tests/estatica/controle.d"}
    report["own_d_not_analysed"] = sorted(set(own_d) - analysed - excluded)
    if report["own_d_not_analysed"] and not args.sdk_only:
        failures.append("Own D sources missing from analysis targets")
    if any(sha(ROOT / path) != digest for path, digest in own_d.items()):
        failures.append("D sources changed during analysis")

    compiler = shutil.which("cl") if unit.WINDOWS else (shutil.which("clang++-18") or shutil.which("clang++"))
    report["cpp_compiler"] = compiler
    if not compiler:
        incomplete.append("Required C++ analyzer unavailable: MSVC or clang++")
    else:
        run("cpp-version", [compiler] if unit.WINDOWS else [compiler, "--version"])
        report["cpp_compiler_sha256"] = sha(Path(compiler))
        extension = ".sarif" if unit.WINDOWS else ".plist"
        parse = sarif_diagnostics if unit.WINDOWS else plist_diagnostics
        for positive in (False, True):
            name = "cpp-control-positive" if positive else "cpp-control-clean"
            target = work / (name + extension)
            step, _ = run(name, native_command(compiler, CONTROLS / "controle.cpp", target, positive=positive, strict=False))
            rows = parse(target) if target.is_file() else None
            expected = "C6011" if unit.WINDOWS else "core.NullDereference"
            valid = rows is not None and (any(r["rule"] == expected for r in rows) if positive else step["codigo_saida"] == 0 and not rows)
            report["controls"][name] = valid
            if not valid: failures.append(name)
        pilot = ROOT / "pilotos/p03-abi/modulo"
        for name, source, macros, language in (
            ("main", pilot / "src/ivt_piloto.cpp", ("IVT_BUILDING_SHARED",), "c++"),
            ("v2", pilot / "src/ivt_piloto.cpp", ("IVT_BUILDING_SHARED", "IVT_PILOTO_ABI_MAJOR=2"), "c++"),
            ("missing", pilot / "src/ivt_piloto.cpp", ("IVT_BUILDING_SHARED", "IVT_PILOTO_OMIT_CANCEL"), "c++"),
            ("header-c", pilot / "src/cabecalho_c.c", (), "c")):
            target = work / ("cpp-" + name + extension)
            step, output = run("cpp-" + name, native_command(compiler, source, target, defines=macros, language=language))
            rows = parse(target) if target.is_file() else None
            entry = {"id": name, "source": normalize_path(str(source)), "sha256": sha(source), "diagnostics": rows}
            report["cpp_targets"].append(entry)
            if step["codigo_saida"] != 0 or rows is None or rows:
                # Saída do compilador no relatório: distingue "warning" de "error" sem baixar artefatos.
                entry["output_tail"] = [l.strip() for l in output.splitlines() if l.strip()][-12:]
                failures.append("C++ analysis " + name)

    report["result"] = "reprovado" if failures else "incompleto" if incomplete else "aprovado_no_escopo"
    report["source_proven_safe"] = False
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "failures": failures, "incomplete": incomplete,
                      "d_targets": len(report["d_targets"]), "cpp_targets": len(report["cpp_targets"]), "controls": report["controls"]}, ensure_ascii=False))
    return 1 if failures else 2 if incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
