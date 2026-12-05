#!/usr/bin/env python3
"""Build and exercise the P10 viewport and pinned 3D alternatives."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import tempfile

import pinned_deps
from p07_pilot import ROOT, WINDOWS, run, verify_checkout
from run_unit_tests import VERSIONS, include_flags

BUILD = ROOT / "build/p10"
CANDIDATES = ROOT / "docs/p10/candidatos.json"


def measure(exe: Path, library: Path, preview: list[str], mesa: bool) -> dict:
    if not WINDOWS:
        return json.loads(run([str(exe), str(library), *preview], capture=True))
    from a06_open_models import prepare_app

    with tempfile.TemporaryDirectory(prefix="ivt-p10-") as temp:
        work = Path(temp)
        app = work / "app"
        info = {}
        if mesa:
            info = prepare_app(ROOT / "out", work, mesa=True)
            os.environ["GALLIUM_DRIVER"] = "llvmpipe"
        else:
            app.mkdir()
            shutil.copy2(ROOT / "out/SDL2.dll", app / "SDL2.dll")
        pilot = shutil.copy2(exe, app / exe.name)
        result = json.loads(run([pilot, str(library), *preview], capture=True))
        if mesa:
            result["mesa_sha256"] = info["mesa_sha256"]
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-dir", type=Path, default=ROOT / ".deps")
    parser.add_argument("--mesa", action="store_true", help="Usar o Mesa WGL x64 fixado pela A06 no Windows")
    parser.add_argument("--preview", type=Path, help="Gravar a imagem sintética em PPM")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/p10.json")
    args = parser.parse_args()
    deps = args.deps_dir.resolve()
    lock = pinned_deps.load_lock(ROOT / "BASE.lock")
    specs = {entry["name"]: entry for entry in lock["dub_dependencies"]}
    sdk = specs["inochi2d"]
    verify_checkout(deps / "inochi2d", sdk)

    sources = {}
    candidates = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    for name, spec in candidates.items():
        path = BUILD / "deps" / name
        if not (path / ".git").exists():
            pinned_deps.fetch_one(spec, path, allow_unpinned=False)
        verify_checkout(path, spec)
        if pinned_deps.git(path, "rev-parse", f"refs/tags/{spec['tag']}^{{commit}}") != spec["commit"]:
            raise RuntimeError(f"Tag de {name} diverge da revisão fixada")
        sources[name] = path

    cmake_build = BUILD / "cmake"
    generator = ["-G", "Visual Studio 17 2022", "-A", "x64"] if WINDOWS else []
    run(["cmake", "-S", str(ROOT / "pilotos/p10-referencia-3d"), "-B", str(cmake_build), *generator,
         "-DCMAKE_BUILD_TYPE=Release", *(f"-D{name.upper()}_SOURCE:PATH={path.as_posix()}"
                                         for name, path in sources.items())])
    run(["cmake", "--build", str(cmake_build), "--config", "Release", "--parallel", "2"])
    candidates_lib = cmake_build / ("p10_candidatos.dll" if WINDOWS else "libp10_candidatos.so")
    exe = BUILD / ("p10_viewport.exe" if WINDOWS else "p10_viewport")
    versions = VERSIONS
    extra = []
    if WINDOWS:
        verify_checkout(deps / "bindbc-sdl", specs["bindbc-sdl"])
        extra.append(f"-I{deps / 'bindbc-sdl/source'}")
        versions = (*VERSIONS, "SDL_2020")
    run(["ldc2", "-i", "-O", f"-of={exe}", f"-I{ROOT / 'source'}", f"-I{ROOT / 'tests/unidade/source'}",
         f"-J{deps / 'inochi2d/shaders'}", *(f"-d-version={v}" for v in versions), *extra,
         *include_flags(deps), str(ROOT / "tests/p10/viewport.d")])
    preview = [str(args.preview.resolve())] if args.preview else []
    measured = measure(exe, candidates_lib, preview, args.mesa)
    report = {
        "schema_version": 1,
        "platform": platform.system(),
        "architecture": platform.machine(),
        "ldc": run(["ldc2", "--version"], capture=True).splitlines()[0],
        "cmake": run(["cmake", "--version"], capture=True).splitlines()[0],
        "candidates_sha256": pinned_deps.sha256(CANDIDATES),
        "sdk": sdk["commit"],
        "candidate_commits": {name: spec["commit"] for name, spec in candidates.items()},
        **measured,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
