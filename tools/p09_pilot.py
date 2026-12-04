#!/usr/bin/env python3
"""Compare the locked Inochi2D physics driver with PBD, XPBD and Box2D."""
from __future__ import annotations

import json
import platform

import pinned_deps
from p07_pilot import ROOT, WINDOWS, run, verify_checkout
from run_unit_tests import VERSIONS, include_flags

BUILD = ROOT / "build/p09"


def main() -> int:
    deps = ROOT / ".deps"
    sdk = next(item for item in pinned_deps.load_lock(ROOT / "BASE.lock")["dub_dependencies"]
               if item["name"] == "inochi2d")
    verify_checkout(deps / "inochi2d", sdk)
    manifest = ROOT / "docs/p09/candidatos.json"
    candidates = json.loads(manifest.read_text(encoding="utf-8"))
    sources = {}
    for name, spec in candidates.items():
        sources[name] = folder = BUILD / "deps" / name
        if not folder.exists():
            pinned_deps.fetch_one(spec, folder, allow_unpinned=False)
        tag = pinned_deps.git(folder, "rev-parse", f"refs/tags/{spec['tag']}^{{commit}}")
        if tag != spec["commit"]:
            raise RuntimeError(f"Tag divergente de {name}")
        verify_checkout(folder, spec)

    cmake_build = BUILD / "cmake"
    generator = ["-G", "Visual Studio 17 2022", "-A", "x64"] if WINDOWS else []
    run(["cmake", "-S", str(ROOT / "pilotos/p09-fisica"), "-B", str(cmake_build), *generator,
         "-DCMAKE_BUILD_TYPE=Release", f"-DBOX2D_SOURCE:PATH={sources['box2d'].as_posix()}",
         f"-DPBD_SOURCE:PATH={sources['positionbaseddynamics'].as_posix()}",
         f"-DEIGEN_SOURCE:PATH={sources['eigen'].as_posix()}"])
    run(["cmake", "--build", str(cmake_build), "--config", "Release", "--parallel", "2"])
    library = cmake_build / ("p09_fisica.dll" if WINDOWS else "libp09_fisica.so")

    binary = BUILD / ("comparacao.exe" if WINDOWS else "comparacao")
    run(["ldc2", "-i", "-O", f"-of={binary}", f"-J{deps / 'inochi2d/shaders'}",
         *(f"-d-version={version}" for version in VERSIONS), *include_flags(deps),
         str(ROOT / "tests/p09/comparacao.d")])
    measurements = json.loads(run([str(binary), str(library)], capture=True))
    report = {
        "platform": platform.system(),
        "architecture": platform.machine(),
        "ldc": run(["ldc2", "--version"], capture=True).splitlines()[0],
        "cmake": run(["cmake", "--version"], capture=True).splitlines()[0],
        "sdk": sdk["commit"],
        "candidates": {name: spec["commit"] for name, spec in candidates.items()},
        "candidates_sha256": pinned_deps.sha256(manifest),
        "pilot_library": {"bytes": library.stat().st_size, "sha256": pinned_deps.sha256(library)},
        **measurements,
    }
    output = ROOT / "artifacts/p09.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {
        "platform": report["platform"], "architecture": report["architecture"],
        "ldc": report["ldc"], "cmake": report["cmake"], "sdk": report["sdk"],
        "candidates": report["candidates"], "manifest_sha256": report["candidates_sha256"],
        "pilot_library": report["pilot_library"], "abi_rejected_calls": report["abi_rejected_calls"],
        "legacy_spring_at_2s": report["legacy_spring_1hz_jump"]["at_2s"],
        "engines": {name: {
            "step_60fps_peak": cases["rates"]["60"]["step_50px"]["peak"],
            "step_60fps_end_peak": cases["rates"]["60"]["step_50px"]["last_half_s_peak"],
            "step_max_delta": max(rate["step_50px"]["max_delta_vs_120"] for rate in cases["rates"].values()),
            "motion_max_delta": max(rate["periodic_xy"]["max_delta_vs_120"] for rate in cases["rates"].values()),
            "motion_rms_vs_sdk": cases["motion_120fps_vs_sdk"]["rms_vs_120"],
            "step_rms_vs_sdk": cases["step_120fps_vs_sdk"]["rms_vs_120"],
            "jump_outside_frames": cases["jump_1m_px"]["frames_outside"],
            "jump_peak_after_reset": cases["jump_reset"]["peak"],
            "output_after_pause": cases["pause_1000s"]["raw"],
            "repeat_60fps_identical": cases["repeat_60fps_identical"],
        } for name, cases in report["engines"].items()},
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
