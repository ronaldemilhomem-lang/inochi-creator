#!/usr/bin/env python3
"""A06 / QC04: open the reference models in the built editor on Windows and time it. Stdlib only.

For each fixture and repetition the tool uses a fresh work folder with a copy of the model and an
isolated configuration (INOCHI_CONFIG_PATH with settings.json marking the quick setup as done, so
the editor opens argv[1]). It starts the .exe, measures with a monotonic clock until the window
title becomes "InochiVTuber - <file name>" ("Inochi Creator - " in the upstream build), keeps the editor running for --settle seconds,
records peak working set and private bytes, terminates it, and records new crash dumps and the
files the editor created. Originals are hashed before and after and must not change.

Times measured on the CI runner (Mesa llvmpipe, no GPU) are informative only. Calibrating the
open-time target needs >= 30 cold opens on the registered hardware profile (metas.json, method).
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
APP_NAMES = ("InochiVTuber", "Inochi Creator")   # fork (B01) e upstream (Q04 abre os dois)
SETTINGS = {"hasDoneQuickSetup": True, "KeepLayerFolder": "Ask"}
MESA_URL = "https://github.com/pal1000/mesa-dist-win/releases/download/26.3.1/mesa3d-26.3.1-release-msvc.7z"
MESA_SHA256 = "64e84cf13d67dd354640bf443ed0445e6a83afd06a5729f0750b3744d633b3f1"
MESA_DLLS = ("opengl32.dll", "libgallium_wgl.dll")
CALIBRATION_NOTE = ("Inconclusivo para calibração: a meta exige >= 30 aberturas a frio no perfil de hardware "
                    "registrado; estes tempos são do runner de CI com OpenGL por software.")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def nearest_rank(values: list[float], percent: float) -> float | None:
    """Percentile by the nearest-rank method (metas.json → metodo.percentis)."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(1, math.ceil(percent / 100 * len(ordered))) - 1]


def summarize(values: list[float]) -> dict:
    return {"n": len(values), "p50": nearest_rank(values, 50), "p95": nearest_rank(values, 95),
            "min": min(values) if values else None, "max": max(values) if values else None}


def expected_titles(model: Path) -> tuple[str, ...]:
    """Título da janela com o modelo aberto, no editor do fork e no do upstream."""
    return tuple(f"{name} - {model.name}" for name in APP_NAMES)


def fixture_result(name: str, runs: list[dict], repeat: int) -> dict:
    opened = [r for r in runs if r["state"] == "opened"]
    return {
        "fixture": name, "repeticoes": repeat, "abertas": len(opened),
        "aprovado": len(opened) == repeat and not any(r["crashdumps"] for r in runs),
        "tempo_ate_janela_s": summarize([r["seconds_to_title"] for r in opened]),
        "pico_working_set_mib": summarize([r["peak_working_set_mib"] for r in opened if r.get("peak_working_set_mib")]),
        "memoria_privada_mib": summarize([r["private_mib"] for r in opened if r.get("private_mib")]),
        "execucoes": runs,
    }


def build_report(results: list[dict], originals: dict, app: dict, repeat: int, settle: float) -> dict:
    changed = sorted(name for name, (before, after) in originals.items() if before != after)
    failures = [f"{r['fixture']}: {r['abertas']}/{r['repeticoes']} aberturas" for r in results if not r["aprovado"]]
    failures += [f"{name}: original alterado" for name in changed]
    return {
        "schema_version": 1, "stage": "A06", "case": "QC04", "app": app, "repeat": repeat, "settle_s": settle,
        "originals_sha256": {name: before for name, (before, _after) in originals.items()},
        "originals_preserved": not changed, "fixtures": results, "failures": failures,
        "result": "aprovado" if not failures else "reprovado",
        "calibracao": CALIBRATION_NOTE, "clean_windows_validated": False, "gpu_validated": False,
    }


# ---------------------------------------------------------------- Windows-only process probes

def _window_titles(pid: int) -> list[str]:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    titles: list[str] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if buffer.value:
                titles.append(buffer.value)
        return True

    user32.EnumWindows(callback_type(callback), 0)
    return titles


def _memory_mib(pid: int) -> tuple[float | None, float | None]:
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                    ("PrivateUsage", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x1000 | 0x0010, False, pid)  # QUERY_LIMITED_INFORMATION | VM_READ
    if not handle:
        return None, None
    try:
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        if not kernel32.K32GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return None, None
        return counters.PeakWorkingSetSize / 2**20, counters.PrivateUsage / 2**20
    finally:
        kernel32.CloseHandle(handle)


def _desktop() -> Path:
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"


def _dumps() -> set[str]:
    folder = _desktop()
    return {p.name for p in folder.glob("inochi-creator*")} if folder.is_dir() else set()


def prepare_app(out_dir: Path, work: Path, mesa: bool, exe: str = "inochi-creator.exe") -> dict:
    app = work / "app"
    shutil.copytree(out_dir, app)
    info = {"executable": exe, "executable_sha256": sha256(app / exe), "gl_backend": "GPU do sistema"}
    if mesa:
        archive = work / "mesa.7z"
        urllib.request.urlretrieve(MESA_URL, archive)
        actual = sha256(archive)
        if actual != MESA_SHA256:
            raise RuntimeError(f"SHA-256 do Mesa divergente: {actual}")
        subprocess.run(["7z", "e", "-y", f"-o{app}", str(archive)] + [f"x64\\{d}" for d in MESA_DLLS],
                       check=True, capture_output=True)
        info.update(gl_backend="Mesa llvmpipe 26.3.1 (software), somente teste", mesa_sha256=actual)
    return info


def open_once(app: Path, model: Path, work: Path, timeout: float, settle: float) -> dict:
    work.mkdir(parents=True)
    config = work / "config"
    config.mkdir()
    (config / "settings.json").write_text(json.dumps(SETTINGS), encoding="utf-8")
    copy = work / "modelo" / model.name
    copy.parent.mkdir()
    shutil.copy2(model, copy)
    env = dict(os.environ, INOCHI_CONFIG_PATH=str(config), GALLIUM_DRIVER="llvmpipe")
    before_dumps = _dumps()
    want = expected_titles(copy)
    start = time.perf_counter()
    process = subprocess.Popen([str(app / "inochi-creator.exe"), str(copy)], cwd=app, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    result = {"state": "timeout", "seconds_to_title": None, "titles_seen": []}
    try:
        while time.perf_counter() - start < timeout:
            if process.poll() is not None:
                result["state"] = f"exited_code_{process.returncode}"
                break
            titles = _window_titles(process.pid)
            for title in titles:
                if title not in result["titles_seen"]:
                    result["titles_seen"].append(title)
            if set(want) & set(titles):
                result.update(state="opened", seconds_to_title=round(time.perf_counter() - start, 3))
                break
            time.sleep(0.05)
        if result["state"] == "opened":
            end = time.perf_counter() + settle
            while time.perf_counter() < end and process.poll() is None:
                time.sleep(0.1)
            if process.poll() is not None:
                result["state"] = f"exited_after_open_code_{process.returncode}"
            else:
                peak, private = _memory_mib(process.pid)
                result.update(peak_working_set_mib=round(peak, 1) if peak else None,
                              private_mib=round(private, 1) if private else None)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(30)
    result["crashdumps"] = sorted(_dumps() - before_dumps)
    result["files_created"] = sorted(p.relative_to(work).as_posix() for p in work.rglob("*")
                                     if p.is_file() and p.relative_to(work).as_posix() not in
                                     ("config/settings.json", f"modelo/{model.name}"))
    result["copy_unchanged"] = sha256(copy) == sha256(model)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-dir", type=Path, required=True, help="Pasta out/ do build (inochi-creator.exe e DLLs)")
    parser.add_argument("--fixture", type=Path, action="append", required=True)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--settle", type=float, default=5)
    parser.add_argument("--mesa", action="store_true", help="Usar Mesa llvmpipe (runner sem GPU)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.name != "nt":
        print("QC04 precisa do editor no Windows", file=sys.stderr)
        return 2
    originals = {f.name: [sha256(f), None] for f in args.fixture}
    with tempfile.TemporaryDirectory(prefix="ivt-a06-") as temp:
        work = Path(temp)
        app_info = prepare_app(args.out_dir, work, args.mesa)
        results = []
        for fixture in args.fixture:
            runs = []
            for index in range(args.repeat):
                run = open_once(work / "app", fixture, work / "runs" / f"{fixture.stem}-{index + 1}",
                                args.timeout, args.settle)
                runs.append(run)
                print(json.dumps({"fixture": fixture.name, "run": index + 1, "state": run["state"],
                                  "s": run["seconds_to_title"]}), flush=True)
            results.append(fixture_result(fixture.name, runs, args.repeat))
    for fixture in args.fixture:
        originals[fixture.name][1] = sha256(fixture)
    report = build_report(results, {k: tuple(v) for k, v in originals.items()}, app_info, args.repeat, args.settle)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    summary = {r["fixture"]: {"abertas": f"{r['abertas']}/{r['repeticoes']}", "p50_s": r["tempo_ate_janela_s"]["p50"],
                              "p95_s": r["tempo_ate_janela_s"]["p95"], "pico_mib": r["pico_working_set_mib"]["max"]}
               for r in results}
    print("::notice title=a06_qc04::" + json.dumps({"result": report["result"], "fixtures": summary,
                                                     "originals_preserved": report["originals_preserved"]},
                                                    ensure_ascii=False))
    return 0 if report["result"] == "aprovado" else 1


if __name__ == "__main__":
    raise SystemExit(main())
