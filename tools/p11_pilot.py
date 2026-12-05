#!/usr/bin/env python3
# Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
"""Prepare pinned P11 assets or run the CPU benchmark from local files."""
from __future__ import annotations

import argparse
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

import pinned_deps
from p07_pilot import ROOT, verify_checkout

DOCS = ROOT / "docs/p11"
PINS = DOCS / "candidatos.json"
BENCHMARK = ROOT / "pilotos/p11-rastreamento/benchmark.py"
PROVIDERS = ("osf0", "osf3", "mediapipe")
RESOLUTIONS = ("640x480", "1280x720")


def asset(cache: Path, spec: dict, prepare: bool) -> Path:
    path = cache / spec["file"]
    if prepare and not path.exists():
        request = Request(spec["url"], headers={
            "User-Agent": "InochiVTuber-TrackingPilot/1.0 (https://github.com/ronaldemilhomem-lang/inochi-creator)"})
        with urlopen(request, timeout=45) as reply:
            data = reply.read(spec.get("bytes", 8 * 1024 * 1024) + 1)
        if sha256(data).hexdigest() != spec["sha256"]:
            raise RuntimeError(f"SHA-256 divergente no download de {path.name}")
        with TemporaryDirectory(prefix="p11-asset-", dir=cache) as work:
            staged = Path(work) / path.name
            staged.write_bytes(data)
            staged.replace(path)
    if not path.is_file() or pinned_deps.sha256(path) != spec["sha256"]:
        raise RuntimeError(f"Arquivo ausente ou alterado: {path.name}")
    return path


def measure(cache: Path, model: Path, photo: Path, provider: str, resolution: str, cwd: Path):
    command = [sys.executable, str(BENCHMARK), "--provider", provider, "--resolution", resolution,
               "--osf", str(cache / "openseeface"), "--task", str(model), "--photo", str(photo),
               "--labels", str(DOCS / "rotulos.json")]
    environment = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                       PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(command, cwd=cwd, check=True, timeout=120, env=environment, text=True,
                            encoding="utf-8", stdout=subprocess.PIPE)
    row = json.loads(result.stdout)
    if row["provider"] != provider or row["input_px"] != [int(n) for n in resolution.split("x")]:
        raise RuntimeError(f"Resultado inesperado do provedor {provider}")
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "build/p11/assets")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/p11.json")
    parser.add_argument("--prepare-only", action="store_true", help="Obter e verificar modelos, fontes e fotografia")
    parser.add_argument("--loopback-only", action="store_true", help="Exigir namespace Linux sem interface externa")
    args = parser.parse_args()
    cache = args.cache.resolve()
    config = json.loads(PINS.read_text(encoding="utf-8"))
    osf = config["openseeface"]
    if args.prepare_only:
        cache.mkdir(parents=True, exist_ok=True)
        if not (cache / "openseeface").exists():
            pinned_deps.fetch_one(osf, cache / "openseeface", allow_unpinned=False)
    verify_checkout(cache / "openseeface", osf)
    if pinned_deps.git(cache / "openseeface", "rev-parse", f"refs/tags/{osf['tag']}^{{commit}}") != osf["commit"]:
        raise RuntimeError("Tag de OpenSeeFace diverge do commit travado")
    mp = config["mediapipe"]
    asset(cache, mp["license_file"], args.prepare_only)
    model = asset(cache, mp["model"], args.prepare_only)
    photo = asset(cache, config["fixture"], args.prepare_only)
    if args.prepare_only:
        print("Modelos, fotografia e fontes de comparação verificados.")
        return
    runtime = {name: metadata.version(name) for name in ("mediapipe", "onnxruntime", "numpy", "opencv-contrib-python")}
    if runtime["mediapipe"] != mp["version"] or f"{sys.version_info.major}.{sys.version_info.minor}" != config["python"]:
        raise RuntimeError("Versão do MediaPipe ou do Python diverge da configuração P11")
    isolated = None
    if sys.platform == "linux":
        rows = Path("/proc/net/dev").read_text(encoding="utf-8").splitlines()[2:]
        isolated = {row.split(":", 1)[0].strip() for row in rows} == {"lo"}
    if args.loopback_only and not isolated:
        raise RuntimeError("O ensaio exige um namespace de rede com apenas loopback")
    with TemporaryDirectory(prefix="ivt-p11-") as work:
        results = [measure(cache, model, photo, provider, shape, Path(work))
                   for shape in RESOLUTIONS for provider in PROVIDERS]
    report = {
        "schema_version": 1,
        "platform": platform.system(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "runtime_versions": runtime,
        "candidate_manifest_sha256": pinned_deps.sha256(PINS),
        "requirements_sha256": pinned_deps.sha256(DOCS / config["requirements"]),
        "labels_sha256": pinned_deps.sha256(DOCS / "rotulos.json"),
        "local_models": True,
        "loopback_only": isolated,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
