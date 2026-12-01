#!/usr/bin/env python3
"""Build and run the P03 C ABI pilot (D <-> C++) and write one JSON report. Stdlib only.

Steps: compare C header constants/functions with the D binding; build the C++ module with
CMake (static /MD, DLL /MT, v2 and incomplete variants, C11 header check); check that each
shared library exports exactly the ABI; build the D test executable in static and dynamic
configurations with DUB (no registry); run both, the dynamic one from a non-ASCII folder;
compare the output digest of both modes. Exit 1 if anything fails. Nothing here approves
a dependency or a build for distribution.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PILOT = Path("pilotos/p03-abi")
ABI_HEADER = Path("native/include/ivt/abi.h")
MODULE_HEADER = PILOT / "modulo/include/ivt_piloto.h"
D_TYPES = PILOT / "d/source/ivt/piloto/types.d"
D_PROTOTYPES = PILOT / "d/source/ivt/piloto/prototypes.d"
WINDOWS = platform.system() == "Windows"
RUN_DIR = "execução-ç"          # pasta do executável dinâmico (nome não ASCII)
MODULE_DIR = "módulos ação"     # pasta do caminho absoluto Unicode
# Somente macros que existem só em C (não precisam de espelho em D).
C_ONLY = {"IVT_ABI_CONTRACT_VERSION", "IVT_ERR_COMMON_LAST", "IVT_ERR_MODULE_FIRST"}


# ---- coerência entre cabeçalhos C e ligação D -----------------------------------------

def evaluate(expression: str) -> int | None:
    text = expression.strip()
    text = re.sub(r"UINT64_C\((\d+)\)", r"\1", text)
    text = text.replace("(", "").replace(")", "").strip()
    text = re.sub(r"(?<=\d)(?:UL|ULL|u|U|L)\b", "", text)
    match = re.fullmatch(r"(\d+)\s*<<\s*(\d+)", text)
    if match:
        return int(match.group(1)) << int(match.group(2))
    if re.fullmatch(r"\d+", text):
        return int(text)
    return None


def c_constants(*texts: str) -> dict[str, int]:
    constants: dict[str, int] = {}
    for text in texts:
        for name, value in re.findall(r"^\s*#\s*define\s+(IVT_\w+)\s+(.+?)\s*(?:/\*.*)?$", text, re.M):
            number = evaluate(value)
            if number is not None:
                constants[name] = number
    return constants


def d_constants(text: str) -> dict[str, int]:
    constants: dict[str, int] = {}
    for name, value in re.findall(r"\b(IVT_\w+)\s*=\s*([^,;\n]+)[,;]", text):
        number = evaluate(value)
        if number is not None:
            constants[name] = number
    return constants


def c_functions(text: str) -> list[str]:
    return re.findall(r"IVT_PILOTO_API\s+[\w\s\*]+?\s+IVT_CALL\s+(ivt_piloto_\w+)\s*\(", text)


def d_functions(text: str) -> list[str]:
    body = text.split("extern (C) @nogc nothrow:", 1)[-1]
    return re.findall(r"\b(ivt_piloto_\w+)\s*\(", body)


def consistency(root: Path) -> dict:
    header_text = (root / ABI_HEADER).read_text(encoding="utf-8")
    module_text = (root / MODULE_HEADER).read_text(encoding="utf-8")
    c = c_constants(header_text, module_text)
    d = d_constants((root / D_TYPES).read_text(encoding="utf-8"))
    mismatched = sorted(f"{n}: C={c[n]} D={d[n]}" for n in c.keys() & d.keys() if c[n] != d[n])
    missing_in_d = sorted(n for n in c.keys() - d.keys() - C_ONLY
                          if not n.endswith(("_VERSION", "_API", "_H")))
    cf = c_functions(module_text)
    df = d_functions((root / D_PROTOTYPES).read_text(encoding="utf-8"))
    return {
        "constantes_comparadas": len(c.keys() & d.keys()),
        "divergentes": mismatched,
        "ausentes_em_d": missing_in_d,
        "funcoes_c": cf,
        "funcoes_iguais": cf == df,
        "ok": not mismatched and not missing_in_d and cf == df and len(cf) > 0,
    }


# ---- exports --------------------------------------------------------------------------

def parse_nm(output: str) -> list[str]:
    names = []
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] in {"T", "t", "W", "D", "B", "R", "i"}:
            names.append(parts[2].split("@")[0])
    return sorted(set(names))


def parse_dumpbin_exports(output: str) -> list[str]:
    names = re.findall(r"^\s+\d+\s+[0-9A-Fa-f]+\s+[0-9A-Fa-f]{8}\s+(\S+)", output, re.M)
    return sorted(set(names))


def parse_dumpbin_dependents(output: str) -> list[str]:
    return sorted({m.strip() for m in re.findall(r"^\s+(\S+\.(?:dll|DLL))\s*$", output, re.M)})


def library_name(stem: str) -> str:
    return f"{stem}.dll" if WINDOWS else f"lib{stem}.so"


def executable_name(stem: str) -> str:
    return f"{stem}.exe" if WINDOWS else stem


def export_check(path: Path, expected: list[str]) -> dict:
    if WINDOWS:
        found = parse_dumpbin_exports(run_text(["dumpbin", "/nologo", "/exports", str(path)]))
        dependents = parse_dumpbin_dependents(run_text(["dumpbin", "/nologo", "/dependents", str(path)]))
    else:
        found = parse_nm(run_text(["nm", "-D", "--defined-only", str(path)]))
        dependents = sorted(set(re.findall(r"^\s*(\S+\.so[.\d]*)\s", run_text(["ldd", str(path)]), re.M)))
    return {
        "arquivo": path.name,
        "exportados": len(found),
        "extras": sorted(set(found) - set(expected)),
        "faltando": sorted(set(expected) - set(found)),
        "dependencias": dependents,
        "ok": set(found) == set(expected),
    }


# ---- execução -------------------------------------------------------------------------

def run_text(command: list[str], **kwargs) -> str:
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", **kwargs)
    return result.stdout + result.stderr


def run_logged(command: list[str], log: Path, **kwargs) -> dict:
    log.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", **kwargs)
    text = result.stdout + result.stderr
    log.write_text(f"$ {' '.join(command)}\n{text}\n[exit {result.returncode}]\n", encoding="utf-8")
    return {"comando": " ".join(command), "codigo_saida": result.returncode,
            "segundos": round(time.monotonic() - start, 3), "log": log.as_posix(), "saida": text}


def first_line(command: list[str]) -> str:
    try:
        return next((l.strip() for l in run_text(command).splitlines() if l.strip()), "")
    except OSError:
        return "indisponível"


def tool_versions() -> dict:
    versions = {"cmake": first_line(["cmake", "--version"]), "ldc2": first_line(["ldc2", "--version"]),
                "dub": first_line(["dub", "--version"]), "python": sys.version.split()[0],
                "sistema": f"{platform.system()} {platform.release()} {platform.machine()}"}
    if WINDOWS:
        banner = re.search(r"Compiler Version (\S+) for (\S+)", run_text(["cl"]))  # banner vai para stderr
        versions["cl"] = f"{banner.group(1)} ({banner.group(2)})" if banner else "indisponível"
        versions["vctools"] = os.environ.get("VCToolsVersion", "")
        versions["windows_sdk"] = os.environ.get("WindowsSDKVersion", "").strip("\\")
    else:
        versions["cxx"] = first_line(["c++", "--version"])
    return versions


def sanitizer_preload(library: str = "libasan.so", compiler: str = "gcc") -> str:
    path = run_text([compiler, f"-print-file-name={library}"]).strip()
    if not os.path.isabs(path):
        raise RuntimeError(f"{library} não encontrada pelo {compiler}")
    return os.path.normpath(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--dub-home", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/abi-piloto.json")
    parser.add_argument("--logs", type=Path, default=ROOT / "artifacts/abi-piloto-logs")
    parser.add_argument("--sanitize", action="store_true", help="Linux: ASan/UBSan nas .so (modo dinâmico)")
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--ambiente", default="não informado")
    parser.add_argument("--only-check-consistency", action="store_true")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    pilot = root / PILOT
    build = pilot / "build"
    report: dict = {"schema_version": 1, "plataforma": "windows-x86_64" if WINDOWS else "linux-x86_64",
                    "sanitizers": bool(args.sanitize), "ambiente": args.ambiente}
    report["coerencia"] = consistency(root)
    if args.only_check_consistency:
        print(json.dumps(report["coerencia"], ensure_ascii=False, indent=2))
        return 0 if report["coerencia"]["ok"] else 1
    report["ferramentas"] = tool_versions()
    failures: list[str] = [] if report["coerencia"]["ok"] else ["coerência C/D"]

    shutil.rmtree(build, ignore_errors=True)
    configure = ["cmake", "-S", str(pilot / "modulo"), "-B", str(build / "cmake")]
    configure += ["-G", "Visual Studio 17 2022", "-A", "x64"] if WINDOWS else ["-DCMAKE_BUILD_TYPE=Release"]
    if args.sanitize:
        configure.append("-DIVT_SANITIZE=ON")
    steps = {"cmake_configurar": run_logged(configure, args.logs / "cmake-configurar.log")}
    if steps["cmake_configurar"]["codigo_saida"] == 0:
        steps["cmake_compilar"] = run_logged(["cmake", "--build", str(build / "cmake"), "--config", "Release"],
                                             args.logs / "cmake-compilar.log")
    output_dir = build / "cmake" / "saida"
    functions = report["coerencia"]["funcoes_c"]
    variants = {"ivt_piloto": functions, "ivt_piloto_v2": functions,
                "ivt_piloto_incompleto": [f for f in functions if f != "ivt_piloto_cancel"]}
    if steps.get("cmake_compilar", {}).get("codigo_saida") == 0:
        report["exports"] = {stem: export_check(output_dir / library_name(stem), expected)
                             for stem, expected in variants.items()}
        failures += [f"exports {s}" for s, r in report["exports"].items() if not r["ok"]]

        environment = dict(os.environ, DUB_HOME=str(args.dub_home))
        for config in ("estatico", "dinamico"):
            command = ["dub", "build", "--root", str(pilot / "d"), "--skip-registry=all", "--compiler=ldc2",
                       "--build=release", f"--config={config}", "--force"]
            if WINDOWS:
                command.append("--arch=x86_64")
            steps[f"dub_{config}"] = run_logged(command, args.logs / f"dub-{config}.log", env=environment)
        report["lnk4098_conflito_crt"] = "LNK4098" in steps["dub_estatico"]["saida"] if WINDOWS else None
        if report["lnk4098_conflito_crt"]:
            failures.append("LNK4098 no executável estático")

        runs: dict = {}
        if steps["dub_estatico"]["codigo_saida"] == 0:
            static_report = build / "relatorio-estatico.json"
            command = [str(build / "d" / executable_name("ivt-abi-teste-estatico")), "--relatorio",
                       str(static_report), "--ambiente", args.ambiente] + (["--medir"] if args.measure else [])
            steps["executar_estatico"] = run_logged(command, args.logs / "executar-estatico.log", cwd=build)
            runs["estatico"] = json.loads(static_report.read_text(encoding="utf-8")) if static_report.is_file() else None
        if steps["dub_dinamico"]["codigo_saida"] == 0:
            run_dir, module_dir = build / RUN_DIR, build / MODULE_DIR
            run_dir.mkdir()
            module_dir.mkdir()
            shutil.copy2(build / "d" / executable_name("ivt-abi-teste-dinamico"), run_dir)
            for stem in variants:
                shutil.copy2(output_dir / library_name(stem), run_dir)
            shutil.copy2(output_dir / library_name("ivt_piloto"), module_dir)
            dynamic_report = build / "relatorio-dinamico.json"
            command = [str(run_dir / executable_name("ivt-abi-teste-dinamico")),
                       "--modulo", library_name("ivt_piloto"), "--variante-v2", library_name("ivt_piloto_v2"),
                       "--variante-incompleta", library_name("ivt_piloto_incompleto"),
                       "--caminho-absoluto", str(module_dir / library_name("ivt_piloto")),
                       "--relatorio", str(dynamic_report), "--ambiente", args.ambiente]
            command += ["--medir"] if args.measure else []
            environment = dict(os.environ)
            if args.sanitize and not WINDOWS:
                # libasan primeiro; libstdc++ junto porque o executável D não a carrega na
                # partida e o interceptador de __cxa_throw precisa dela ao iniciar.
                preload = f"{sanitizer_preload()} {sanitizer_preload('libstdc++.so.6', 'g++')}"
                environment["LD_PRELOAD"] = preload
                environment["ASAN_OPTIONS"] = "detect_leaks=1:abort_on_error=1"
                environment["LSAN_OPTIONS"] = f"suppressions={pilot / 'lsan.supp'}:print_suppressions=1"
                environment["UBSAN_OPTIONS"] = "print_stacktrace=1:halt_on_error=1"
                # O interceptador de dlopen do ASan passa a ser o "chamador": o RUNPATH
                # $ORIGIN do executável deixa de valer para nomes simples (teste L04).
                environment["LD_LIBRARY_PATH"] = str(run_dir)
                report["sanitizer_ambiente"] = {k: environment[k] for k in (
                    "LD_PRELOAD", "ASAN_OPTIONS", "LSAN_OPTIONS", "UBSAN_OPTIONS", "LD_LIBRARY_PATH")}
            steps["executar_dinamico"] = run_logged(command, args.logs / "executar-dinamico.log",
                                                    cwd=run_dir, env=environment)
            runs["dinamico"] = json.loads(dynamic_report.read_text(encoding="utf-8")) if dynamic_report.is_file() else None
        report["execucoes"] = runs
        for mode in ("estatico", "dinamico"):
            step = steps.get(f"executar_{mode}")
            run = runs.get(mode)
            if step is None or step["codigo_saida"] != 0 or not run or run.get("resultado") != "aprovado":
                failures.append(f"execução {mode}")
        digests = {m: (r or {}).get("digest_sha256") for m, r in runs.items()}
        report["digests"] = digests
        report["digests_iguais"] = len(set(digests.values())) == 1 and None not in digests.values() and len(digests) == 2
        if not report["digests_iguais"]:
            failures.append("digests diferentes entre modos")
    for name, step in steps.items():
        if step["codigo_saida"] != 0:
            failures.append(f"passo {name}")
        step.pop("saida", None)
    report["passos"] = steps
    report["falhas"] = sorted(set(failures))
    report["resultado"] = "aprovado" if not failures else "reprovado"

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = {m: f"{(r or {}).get('aprovados')}/{(r or {}).get('reprovados')}" for m, r in report.get("execucoes", {}).items()}
    summary = {"resultado": report["resultado"], "plataforma": report["plataforma"], "sanitizers": args.sanitize,
               "aprovados/reprovados": counts, "digests_iguais": report.get("digests_iguais"),
               "lnk4098": report.get("lnk4098_conflito_crt"), "falhas": report["falhas"]}
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::notice title=abi_piloto::{json.dumps(summary, ensure_ascii=False)}")
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
