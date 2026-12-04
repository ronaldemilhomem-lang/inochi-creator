#!/usr/bin/env python3
"""Compile and execute the P07 comparison with the locked SDK and UI sources."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import subprocess

import pinned_deps
from run_unit_tests import VERSIONS, include_flags

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build/p07"
WINDOWS = platform.system() == "Windows"


def run(command: list[str], *, capture: bool = False) -> str:
    result = subprocess.run(command, cwd=ROOT, check=True, timeout=900,
                            text=True, encoding="utf-8", stdout=subprocess.PIPE if capture else None)
    return result.stdout or ""


def verify_checkout(path: Path, spec: dict) -> None:
    # The SDK has recorded patches. Other checkouts may be Git submodules
    # whose .git is a file, so check the clean worktree with Git directly.
    if spec.get("patches"):
        matches = pinned_deps.checkout_matches(path, spec)
    else:
        git = pinned_deps.git
        matches = (git(path, "rev-parse", "HEAD") == spec["commit"]
                   and git(path, "rev-parse", "HEAD^{tree}") == spec["tree"]
                   and not git(path, "status", "--porcelain", "--untracked-files=no"))
    if not matches:
        raise RuntimeError(f"Revisão, árvore ou arquivos modificados em {path.name}")
    for item in spec.get("license_files", []) + spec.get("source_files", []):
        if pinned_deps.sha256(path / item["file"]) != item["sha256"]:
            raise RuntimeError(f"SHA-256 divergente em {path.name}/{item['file']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-dir", type=Path, default=ROOT / ".deps")
    parser.add_argument("--imgui", type=Path, help="Cópia local do exato submódulo registrado em BASE.lock")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/p07.json")
    args = parser.parse_args()
    deps = args.deps_dir.resolve()
    candidates_path = ROOT / "docs/p07/candidatos.json"
    candidates = json.loads(candidates_path.read_text(encoding="utf-8"))
    lock = pinned_deps.load_lock(ROOT / "BASE.lock")
    specs = {entry["name"]: entry for entry in lock["dub_dependencies"]}
    sdk = specs["inochi2d"]
    verify_checkout(deps / "inochi2d", sdk)

    comparison = candidates["imguizmo"]
    imguizmo = BUILD / "deps/imguizmo"
    if not imguizmo.exists():
        pinned_deps.fetch_one(comparison, imguizmo, allow_unpinned=False)
    verify_checkout(imguizmo, comparison)
    if pinned_deps.git(imguizmo, "rev-parse", f"refs/tags/{comparison['tag']}^{{commit}}") != comparison["commit"]:
        raise RuntimeError("Tag do ImGuizmo diverge da revisão fixada")

    original = candidates["imgui"]
    imgui_spec = next(sub for sub in specs[original["package"]]["submodules"]
                     if sub["path"] == original["submodule"])
    imgui = (args.imgui or deps / original["package"] / original["submodule"]).resolve()
    verify_checkout(imgui, imgui_spec)

    extension = ".exe" if WINDOWS else ""
    editor_test = BUILD / f"p07_timeline{extension}"
    run(["ldc2", "-i", "-O", f"-of={editor_test}", f"-I{ROOT / 'source'}", f"-J{deps / 'inochi2d/shaders'}",
         *(f"-d-version={version}" for version in VERSIONS), *include_flags(deps),
         str(ROOT / "tests/p07/timeline.d")])
    editor_result = json.loads(run([str(editor_test), str(BUILD / "animacao.inp")], capture=True))

    cmake_build = BUILD / "cmake"
    generator = ["-G", "Visual Studio 17 2022", "-A", "x64"] if WINDOWS else []
    run(["cmake", "-S", str(ROOT / "pilotos/p07-sequenciador"), "-B", str(cmake_build), *generator,
         "-DCMAKE_BUILD_TYPE=Release", f"-DIMGUI_SOURCE:PATH={imgui.as_posix()}",
         f"-DIMGUIZMO_SOURCE:PATH={imguizmo.as_posix()}"])
    run(["cmake", "--build", str(cmake_build), "--config", "Release", "--parallel", "2"])
    comparison_result = json.loads(run([str(cmake_build / f"p07_imguizmo{extension}")], capture=True))

    result = {
        "schema_version": 1,
        "platform": platform.system(),
        "architecture": platform.machine(),
        "ldc": run(["ldc2", "--version"], capture=True).splitlines()[0],
        "cmake": run(["cmake", "--version"], capture=True).splitlines()[0],
        "candidates_sha256": pinned_deps.sha256(candidates_path),
        "sdk": sdk["commit"],
        "imguizmo": comparison["commit"],
        "imgui": imgui_spec["commit"],
        "timeline": editor_result,
        "comparison": comparison_result,
    }
    report = json.dumps(result, indent=2) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(report, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
