#!/usr/bin/env python3
"""Compare P08 curves with the pinned SDK, ImCurveEdit and ImPlot."""
from __future__ import annotations

import json
import platform

import pinned_deps
from p07_pilot import ROOT, WINDOWS, run, verify_checkout
from run_unit_tests import VERSIONS, include_flags

BUILD = ROOT / "build/p08"


def main() -> int:
    deps = ROOT / ".deps"
    specs = {item["name"]: item for item in pinned_deps.load_lock(ROOT / "BASE.lock")["dub_dependencies"]}
    manifest = ROOT / "docs/p08/candidatos.json"
    candidates = json.loads(manifest.read_text(encoding="utf-8"))
    imguizmo = json.loads((ROOT / "docs/p07/candidatos.json").read_text(encoding="utf-8"))["imguizmo"]
    imguizmo["source_files"] += candidates["imguizmo_curve_sources"]
    libraries = {
        "imgui": next(item for item in specs["i2d-imgui"]["submodules"] if item["path"] == "deps/cimgui/imgui"),
        "imguizmo": imguizmo,
        "implot": candidates["implot"],
    }
    sources = {name: BUILD / "deps" / name for name in libraries}
    sources["imgui"] = deps / "i2d-imgui/deps/cimgui/imgui"
    for name, spec in libraries.items():
        folder = sources[name]
        if "tag" in spec:
            if not folder.exists():
                pinned_deps.fetch_one(spec, folder, allow_unpinned=False)
            if pinned_deps.git(folder, "rev-parse", f"refs/tags/{spec['tag']}^{{commit}}") != spec["commit"]:
                raise RuntimeError(f"Tag divergente de {name}")
        verify_checkout(folder, spec)

    verify_checkout(deps / "inochi2d", specs["inochi2d"])
    extension = ".exe" if WINDOWS else ""
    results = {}
    for stage, source in (("p07", "tests/p07/timeline.d"), ("p08", "tests/p08/curvas.d")):
        binary = BUILD / f"{stage}_numerico{extension}"
        run(["ldc2", "-i", "-O", f"-of={binary}", f"-I{ROOT / 'source'}", f"-J{deps / 'inochi2d/shaders'}",
             *(f"-d-version={version}" for version in VERSIONS), *include_flags(deps), str(ROOT / source)])
        extra = [str(BUILD / "animacao.inp")] if stage == "p07" else []
        results[stage] = json.loads(run([str(binary), *extra], capture=True))

    cmake_build = BUILD / "cmake"
    generator = ["-G", "Visual Studio 17 2022", "-A", "x64"] if WINDOWS else []
    run(["cmake", "-S", str(ROOT / "pilotos/p08-curvas"), "-B", str(cmake_build), *generator,
         "-DCMAKE_BUILD_TYPE=Release", *(f"-D{name.upper()}_SOURCE:PATH={path.as_posix()}"
                                       for name, path in sources.items())])
    run(["cmake", "--build", str(cmake_build), "--config", "Release", "--parallel", "2"])
    comparison = json.loads(run([str(cmake_build / f"p08_comparacao{extension}")], capture=True))
    result = {
        "schema_version": 1,
        "platform": platform.system(),
        "sdk": specs["inochi2d"]["commit"],
        "ldc": run(["ldc2", "--version"], capture=True).splitlines()[0],
        "dependencies": {name: spec["commit"] for name, spec in libraries.items()},
        "candidates_sha256": pinned_deps.sha256(manifest),
        "timeline_regression": results["p07"],
        "curves": results["p08"],
        "comparison": comparison,
    }
    content = json.dumps(result, indent=2) + "\n"
    output = ROOT / "artifacts/p08.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")
    print(content, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
