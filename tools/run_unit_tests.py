#!/usr/bin/env python3
"""Q02 unit tests against the pinned inochi2d SDK: build, run, coverage and mutations. Stdlib only.

Builds tests/unidade/source with LDC like the editor (-release -O), optionally with -cov,
runs it (Linux: software OpenGL via EGL; Windows: --sem-gl), measures line coverage of the
SDK modules listed in docs/qualidade/cobertura.json against the audit Q05 targets and the
recorded baseline, and (--mutations) checks that injected SDK defects make the suite fail.
Exit 1 on failing tests, coverage below baseline (with --require-baseline) or an undetected
mutation. The SDK sources are never modified in place: mutations use a temporary copy.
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
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import pinned_deps  # noqa: E402
import q01_fixtures  # noqa: E402

WINDOWS = platform.system() == "Windows"
SOURCES = ROOT / "tests/unidade/source"
COVERAGE = ROOT / "docs/qualidade/cobertura.json"
PACKAGES = ("inochi2d", "imagefmt", "inmath", "i2d-opengl", "fghj", "numem", "bcaa", "mir-core",
            "mir-algorithm", "bindbc-loader")
VERSIONS = ("InDoesRender", "GL_32", "GL_ARB_gl_spirv", "GL_KHR_blend_equation_advanced",
            "GL_ARB_texture_filter_anisotropic")
SDK = "inochi2d/source/inochi2d/"

# Defeitos injetados numa cópia do SDK; cada um precisa reprovar a suíte.
MUTATIONS = [
    {"id": "U01", "area": "geometria", "arquivo": "math/triangle.d",
     "de": "    return !(hasNeg && hasPos);\n}\n\n\nint[] findSurroundingTriangle",
     "para": "    return !(hasNeg || hasPos);\n}\n\n\nint[] findSurroundingTriangle"},
    {"id": "U02", "area": "geometria", "arquivo": "core/meshdata.d",
     "de": "bool cw = cross(vec3(vertB-vertA, 0), vec3(vertC-vertA, 0)).z < 0;",
     "para": "bool cw = cross(vec3(vertB-vertA, 0), vec3(vertC-vertA, 0)).z > 0;"},
    {"id": "U03", "area": "geometria", "arquivo": "math/transform.d",
     "de": "mat4.scaling(this.scale.x, this.scale.y, 1);", "para": "mat4.scaling(this.scale.y, this.scale.x, 1);"},
    {"id": "U04", "area": "geometria", "arquivo": "core/nodes/package.d",
     "de": "offsetTransform.scale.x *= value;", "para": "offsetTransform.scale.x += value;"},
    {"id": "U05", "area": "parametros", "arquivo": "core/param/binding.d",
     "de": "        return p0.lerp(p1, offset.x);", "para": "        return p1.lerp(p0, offset.x);"},
    {"id": "U06", "area": "parametros", "arquivo": "core/param/binding.d",
     "de": "ulong px = leftKeypoint.x + ((offset.x >= 0.5) ? 1 : 0);",
     "para": "ulong px = leftKeypoint.x + ((offset.x > 0.5) ? 1 : 0);"},
    {"id": "U07", "area": "parametros", "arquivo": "core/param/package.d",
     "de": "            clamp(off.x, 0, 1),", "para": "            off.x,"},
    {"id": "U08", "area": "parametros", "arquivo": "core/param/package.d",
     "de": "offset = (val - pos[i]) / (pos[i + 1] - pos[i]);", "para": "offset = (val - pos[i]);"},
    {"id": "U09", "area": "parametros", "arquivo": "core/param/package.d",
     "de": "            binding.insertKeypoints(axis, index);", "para": "            binding.insertKeypoints(axis, 0);"},
    {"id": "U10", "area": "fisica", "arquivo": "core/nodes/drivers/simplephysics.d",
     "de": "float h = min(deltaTime(), 10);", "para": "float h = min(deltaTime(), 0.05);"},
    {"id": "U11", "area": "fisica", "arquivo": "core/nodes/drivers/simplephysics.d",
     "de": "dd -= dAngle * driver.getAngleDamping() * critDamp;", "para": "dd += dAngle * driver.getAngleDamping() * critDamp;"},
    {"id": "U12", "area": "fisica", "arquivo": "core/nodes/drivers/simplephysics.d",
     "de": "                paramVal = vec2(a, relLength);", "para": "                paramVal = vec2(relLength, a);"},
    {"id": "U13", "area": "serializacao", "arquivo": "core/meshdata.d",
     "de": "            serializer.putKey(\"origin\");\n            origin.serialize(serializer);\n",
     "para": ""},
    {"id": "U14", "area": "serializacao", "arquivo": "fmt/package.d",
     "de": "\n        app ~= EXT_SECTION;\n        app ~= nativeToBigEndian(cast(uint)p.extData.length)[0..4];",
     "para": "\n        app ~= EXT_SECTION;\n        app ~= nativeToBigEndian(cast(uint)p.extData.length + 1)[0..4];"},
    {"id": "U15", "area": "serializacao", "arquivo": "fmt/binfmt.d",
     "de": "    return buffer.length >= section.length && buffer[0..section.length] == section;",
     "para": "    return true;"},
    {"id": "U16", "area": "serializacao", "arquivo": "core/param/package.d",
     "de": "        serializer.putKey(\"axis_points\");", "para": "        serializer.putKey(\"axis_pontos\");"},
]


def run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", **kwargs)


def include_flags(deps_dir: Path, sdk_dir: Path | None = None) -> list[str]:
    flags = []
    for name in PACKAGES:
        base = sdk_dir if (name == "inochi2d" and sdk_dir) else deps_dir / name
        for suffix in ("", "source", "src"):
            if (base / suffix).is_dir():
                flags.append(f"-I{base / suffix}")
    return flags


def build_command(output: Path, deps_dir: Path, coverage: bool, sdk_dir: Path | None = None,
                  extra_flags: tuple[str, ...] = ()) -> list[str]:
    sdk = sdk_dir or deps_dir / "inochi2d"
    command = ["ldc2", "-i", "-release", "-O", f"-of={output}", f"-J{sdk / 'shaders'}", f"-I{SOURCES}"]
    command += [f"-d-version={v}" for v in VERSIONS] + include_flags(deps_dir, sdk_dir)
    command += ["-cov"] if coverage else []
    command += list(extra_flags)
    command += sorted(str(p) for p in SOURCES.glob("*.d"))
    return command


def build(output: Path, deps_dir: Path, coverage: bool, sdk_dir: Path | None = None) -> subprocess.CompletedProcess:
    return run(build_command(output, deps_dir, coverage, sdk_dir), timeout=900)


def parse_lst(text: str) -> tuple[int, int] | None:
    """(linhas executadas, linhas executáveis) de um .lst do -cov."""
    covered = total = 0
    for line in text.splitlines():
        match = re.match(r"^\s*(\d+)\|", line)
        if match:
            total += 1
            covered += int(match.group(1)) > 0
    return (covered, total) if total else None


def coverage_report(run_dir: Path) -> dict:
    config = json.loads(COVERAGE.read_text(encoding="utf-8"))
    measured = {}
    for lst in run_dir.glob("*.lst"):
        tail = lst.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:]
        source = re.match(r"^(.*?\.d) (?:is \d+% covered|has no code)", tail[0]) if tail else None
        if not source:
            continue
        normalized = source.group(1).replace("\\", "/")
        for module in config["modulos"]:
            if normalized.endswith(SDK + module["arquivo"]):
                counts = parse_lst(lst.read_text(encoding="utf-8", errors="replace"))
                if counts:
                    measured[module["arquivo"]] = counts
    rows = []
    for module in config["modulos"]:
        covered, total = measured.get(module["arquivo"], (0, 0))
        percent = round(100 * covered / total, 1) if total else 0.0
        baseline = module.get("linha_de_base")
        rows.append({"arquivo": module["arquivo"], "area": module["area"], "meta": module["meta"],
                     "linhas": total, "executadas": covered, "percentual": percent,
                     "linha_de_base": baseline, "atinge_meta": percent >= module["meta"],
                     "abaixo_da_linha_de_base": baseline is not None and percent < baseline})
    return {"modulos": rows, "medidos": len(measured), "esperados": len(config["modulos"])}


def format_coverage_config(config: dict) -> str:
    """JSON com um módulo por linha (diffs legíveis quando a linha de base sobe)."""
    head = {k: v for k, v in config.items() if k != "modulos"}
    lines = [f" {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}," for k, v in head.items()]
    modules = [f"  {json.dumps(m, ensure_ascii=False)}" for m in config["modulos"]]
    return "{\n" + "\n".join(lines) + '\n "modulos": [\n' + ",\n".join(modules) + "\n ]\n}\n"


def run_suite(exe: Path, run_dir: Path, corpus: Path, no_gl: bool) -> tuple[subprocess.CompletedProcess, dict | None]:
    shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(parents=True)
    report = run_dir / "relatorio.json"
    command = [str(exe), "--relatorio", str(report), "--corpus", str(corpus)] + (["--sem-gl"] if no_gl else [])
    result = run(command, cwd=run_dir, timeout=900, env=dict(os.environ, LIBGL_ALWAYS_SOFTWARE="1"))
    return result, (json.loads(report.read_text(encoding="utf-8")) if report.is_file() else None)


def mutation_check(deps_dir: Path, work: Path, corpus: Path, no_gl: bool) -> list[dict]:
    results = []
    sdk_copy = work / "sdk"
    shutil.copytree(deps_dir / "inochi2d", sdk_copy, ignore=shutil.ignore_patterns(".git", ".dub"))
    for mutation in MUTATIONS:
        path = sdk_copy / "source/inochi2d" / mutation["arquivo"]
        original = path.read_text(encoding="utf-8")
        entry = {"id": mutation["id"], "area": mutation["area"], "arquivo": mutation["arquivo"]}
        if original.count(mutation["de"]) != 1:
            results.append({**entry, "resultado": "trecho_nao_unico"})
            continue
        path.write_text(original.replace(mutation["de"], mutation["para"]), encoding="utf-8")
        try:
            exe = work / ("mutante.exe" if WINDOWS else "mutante")
            built = build(exe, deps_dir, coverage=False, sdk_dir=sdk_copy)
            if built.returncode:
                results.append({**entry, "resultado": "nao_compilou", "log": (built.stdout + built.stderr)[-800:]})
                continue
            outcome, report = run_suite(exe, work / "execucao", corpus, no_gl)
            failed = [c["id"] for c in (report or {}).get("casos", []) if c["resultado"] != "aprovado"]
            detected = outcome.returncode != 0
            results.append({**entry, "resultado": "detectada" if detected else "NAO_DETECTADA",
                            "codigo_saida": outcome.returncode, "casos_reprovados": failed})
        finally:
            path.write_text(original, encoding="utf-8")
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-dir", type=Path, default=ROOT / ".deps")
    parser.add_argument("--work", type=Path, default=ROOT / "build/unidade")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/unidade.json")
    parser.add_argument("--prepare-deps", action="store_true", help="Obter/conferir os 10 pacotes pelo BASE.lock")
    parser.add_argument("--sem-gl", action="store_true", help="Pular casos com OpenGL (sempre no Windows)")
    parser.add_argument("--coverage", action="store_true")
    parser.add_argument("--require-baseline", action="store_true", help="Reprovar cobertura abaixo da linha de base")
    parser.add_argument("--update-baseline", action="store_true", help="Gravar a cobertura medida como linha de base")
    parser.add_argument("--mutations", action="store_true")
    parser.add_argument("--only-mutation", action="append", default=[])
    args = parser.parse_args(argv)
    no_gl = args.sem_gl or WINDOWS
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)

    report: dict = {"schema_version": 1, "plataforma": "windows-x86_64" if WINDOWS else "linux-x86_64",
                    "sem_gl": no_gl, "sdk_commit": None, "falhas": []}
    lock = pinned_deps.load_lock(ROOT / "BASE.lock")
    deps = {d["name"]: d for d in lock["dub_dependencies"]}
    report["sdk_commit"] = deps["inochi2d"]["commit"]
    if args.prepare_deps:
        report["dependencias"] = [pinned_deps.fetch_one(deps[name], args.deps_dir / name, False)["status"]
                                  for name in PACKAGES]
    corpus = work / "corpus"
    shutil.rmtree(corpus, ignore_errors=True)
    q01_fixtures.main(["generate", "--output", str(corpus)])

    exe = work / ("unidade.exe" if WINDOWS else "unidade")
    start = time.monotonic()
    built = build(exe, args.deps_dir, coverage=args.coverage)
    report["compilacao"] = {"codigo_saida": built.returncode, "segundos": round(time.monotonic() - start, 1),
                            "cobertura": args.coverage, "flags": "-i -release -O" + (" -cov" if args.coverage else "")}
    if built.returncode:
        report["compilacao"]["log"] = (built.stdout + built.stderr)[-3000:]
        report["falhas"].append("compilação")
    else:
        outcome, suite = run_suite(exe, work / "execucao", corpus, no_gl)
        report["saida"] = outcome.stdout[-20000:]
        report["suite"] = suite
        if outcome.returncode or not suite or suite.get("resultado") != "aprovado":
            report["falhas"].append("suíte")
        if args.coverage:
            cov = coverage_report(work / "execucao")
            report["cobertura"] = cov
            if cov["medidos"] != cov["esperados"]:
                report["falhas"].append("módulos de cobertura não medidos")
            if args.require_baseline and any(m["abaixo_da_linha_de_base"] for m in cov["modulos"]):
                report["falhas"].append("cobertura abaixo da linha de base")
            if args.update_baseline:
                config = json.loads(COVERAGE.read_text(encoding="utf-8"))
                measured = {m["arquivo"]: m["percentual"] for m in cov["modulos"]}
                for module in config["modulos"]:
                    module["linha_de_base"] = max(module.get("linha_de_base") or 0, measured[module["arquivo"]])
                COVERAGE.write_text(format_coverage_config(config), encoding="utf-8")
    if args.mutations and not report["falhas"]:
        global MUTATIONS
        if args.only_mutation:
            MUTATIONS = [m for m in MUTATIONS if m["id"] in args.only_mutation]
        with tempfile.TemporaryDirectory(prefix="ivt-q02-mut-") as temporary:
            mutations = mutation_check(args.deps_dir, Path(temporary), corpus, no_gl)
        report["mutacoes"] = mutations
        missed = [m["id"] for m in mutations if m["resultado"] != "detectada"]
        if missed:
            report["falhas"].append(f"mutações não detectadas: {missed}")
    report["resultado"] = "aprovado" if not report["falhas"] else "reprovado"

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    suite = report.get("suite") or {}
    summary = {"resultado": report["resultado"], "plataforma": report["plataforma"], "sem_gl": no_gl,
               "casos": f"{suite.get('aprovados')}/{suite.get('reprovados')}",
               "achados": sum(1 for c in suite.get("casos", []) if c["tipo"] == "achado"),
               "cobertura": {m["arquivo"]: m["percentual"] for m in report.get("cobertura", {}).get("modulos", [])},
               "mutacoes": (f"{sum(m['resultado'] == 'detectada' for m in report['mutacoes'])}/{len(report['mutacoes'])}"
                            if "mutacoes" in report else None),
               "falhas": report["falhas"]}
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::notice title=unidade_q02::{json.dumps(summary, ensure_ascii=False)}")
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if not report["falhas"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
