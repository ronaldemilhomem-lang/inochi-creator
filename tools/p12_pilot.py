#!/usr/bin/env python3
# Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
"""Prepare pinned P12 assets separately from offline CPU inference."""
from __future__ import annotations

import argparse
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

import pinned_deps
from p11_pilot import ROOT, asset

DOCS = ROOT / "docs/p12"
PINS = DOCS / "candidatos.json"
PILOT = ROOT / "pilotos/p12-rastreamento"
CHECK = ROOT / "tests/p12/calibracao_test.py"
PROFILES = ("pose_lite", "pose_full", "hand")


def run(script, args, cwd):
    environment = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                       PYTHONPATH=str(PILOT), PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([sys.executable, str(script), *args], cwd=cwd, check=True, timeout=120, env=environment,
                            encoding="utf-8", stdout=subprocess.PIPE)
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "build/p12/assets")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/p12.json")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--loopback-only", action="store_true")
    args = parser.parse_args()
    cache = args.cache.resolve()
    config = json.loads(PINS.read_text(encoding="utf-8"))
    if args.prepare_only:
        cache.mkdir(parents=True, exist_ok=True)
    assets = {name: asset(cache, spec, args.prepare_only) for name, spec in config["assets"].items()}
    if args.prepare_only:
        print("Modelos e fotografias de P12 verificados.")
        return
    runtime = {name: metadata.version(name) for name in ("mediapipe", "numpy", "opencv-contrib-python")}
    if runtime != {"mediapipe": "0.10.35", "numpy": "2.2.6", "opencv-contrib-python": "4.12.0.88"} or sys.version_info[:2] != (3, 12):
        raise RuntimeError("Use o ambiente Python e os wheels fixados na P11")
    isolated = None
    if sys.platform == "linux":
        rows = Path("/proc/net/dev").read_text(encoding="utf-8").splitlines()[2:]
        isolated = {row.split(":", 1)[0].strip() for row in rows} == {"lo"}
    if args.loopback_only and not isolated:
        raise RuntimeError("O ensaio exige uma rede com apenas loopback")
    labels = DOCS / "rotulos.json"
    with TemporaryDirectory(prefix="ivt-p12-") as work:
        checks = run(CHECK, [], work)
        results = []
        for profile in PROFILES:
            photo = assets["hand_photo" if profile == "hand" else "pose_photo"]
            measured = run(PILOT / "benchmark.py", ["--profile", profile, "--model", str(assets[profile]),
                           "--photo", str(photo), "--overlap", str(assets["overlap_photo"]), "--labels", str(labels)], work)
            if measured["profile"] != profile:
                raise RuntimeError(f"Resultados de perfil divergentes em {profile}")
            results.append(measured)
    report = {"schema_version": 1, "platform": platform.system(), "architecture": platform.machine(),
              "python": platform.python_version(), "runtime_versions": runtime, "local_models": True,
              "loopback_only": isolated, "input_px": [640, 480], "frame_timeline_hz": 30,
              "candidate_manifest_sha256": pinned_deps.sha256(PINS), "labels_sha256": pinned_deps.sha256(labels),
              "requirements_sha256": pinned_deps.sha256(ROOT / config["requirements"]),
              "calibration_checks": checks, "results": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
