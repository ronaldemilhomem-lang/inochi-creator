#!/usr/bin/env python3
"""Record an actual environment/build attempt without approving the baseline."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def run_version(command: str) -> dict:
    executable = shutil.which(command)
    if executable is None:
        return {"available": False}
    try:
        result = subprocess.run([executable, "--version"], capture_output=True,
                                text=True, timeout=15, errors="replace")
        return {"available": True, "exit_code": result.returncode,
                "version_output": (result.stdout + result.stderr)[:10000]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": True, "error": str(exc)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Attempt an experimental application build")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--source-root", type=Path, default=ROOT,
                        help="Source tree to diagnose/build; useful for untouched upstream")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/baseline-probe.json")
    parser.add_argument("--pinned-dub-home", type=Path,
                        help="Build fixado (A04): DUB_HOME isolado, --skip-registry=all, release")
    args = parser.parse_args()
    source_root = args.source_root.resolve()
    if args.timeout <= 0:
        parser.error("timeout precisa ser positivo")
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "schema_version": 1,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": {"os": platform.platform(), "architecture": platform.machine(),
                        "logical_cpu_count": os.cpu_count(), "target_windows_x64": platform.system() == "Windows" and platform.machine().lower() in {"amd64", "x86_64"}},
        "tools": {name: run_version(name) for name in ("git", "python", "ldc2", "dub", "cmake", "ninja")},
        "manifest_sha256": hashlib.sha256((source_root / "dub.sdl").read_bytes()).hexdigest(),
        "probe_only": not args.build,
        "application_build": "not_attempted",
        "application_executed": False,
        "clean_windows_validated": False,
        "baseline_approved": False,
        "pinned": bool(args.pinned_dub_home),
    }
    code = 0
    if args.build:
        required = [name for name in ("ldc2", "dub", "cmake") if not report["tools"][name]["available"]]
        if platform.system() == "Windows":
            required += [name for name in ("cl", "rc") if shutil.which(name) is None]
        if required:
            report["application_build"] = "blocked"
            report["missing_tools"] = required
            code = 2
        else:
            config = "win32-full" if platform.system() == "Windows" else "linux-full"
            commands = []
            env = None
            if args.pinned_dub_home:
                # rc.exe directly: `dub build --config=meta` would also build dependencies
                # in their default configuration (A05 diagnostic), unlike the real build.
                if platform.system() == "Windows":
                    commands.append(["rc.exe", "/v", "build-aux\\windows\\inochi-creator.rc"])
                commands.append(["dub", "build", "--skip-registry=all", "--compiler=ldc2", "--arch=x86_64",
                                 "--build=release", f"--config={config}"])
                env = dict(os.environ, DUB_HOME=str(args.pinned_dub_home.resolve()))
                report["dub_home"] = str(args.pinned_dub_home.resolve())
                if platform.system() == "Windows":
                    # /Brepro: MSVC compiler and linker write content hashes instead of timestamps.
                    # A05 showed two clean builds become bit-identical with it (and differ without).
                    for variable in ("CL", "LINK"):
                        env[variable] = " ".join(filter(None, ["/Brepro", os.environ.get(variable, "")]))
                    report["deterministic_flags"] = {"CL": env["CL"], "LINK": env["LINK"]}
            else:
                if platform.system() == "Windows":
                    commands.append(["dub", "build", "--config=meta", "--yes"])
                commands.append(["dub", "build", "--compiler=ldc2", "--arch=x86_64", f"--config={config}", "--yes"])
            log = output.with_suffix(".log")
            report["commands"] = commands
            start = time.monotonic()
            with log.open("w", encoding="utf-8") as stream:
                for command in commands:
                    stream.write(json.dumps(command) + "\n")
                    stream.flush()
                    try:
                        result = subprocess.run(command, cwd=source_root, stdout=stream,
                                                stderr=subprocess.STDOUT, timeout=args.timeout, env=env)
                        code = result.returncode
                        report["application_build"] = "compiled" if code == 0 else "failed"
                    except subprocess.TimeoutExpired:
                        code = 124
                        report["application_build"] = "timed_out"
                    if code:
                        break
            report["duration_seconds"] = round(time.monotonic() - start, 3)
            report["log_filename"] = log.name
            artifact = source_root / "out" / ("inochi-creator.exe" if platform.system() == "Windows" else "inochi-creator")
            if code == 0:
                if not artifact.is_file():
                    report["application_build"] = "failed_no_executable"
                    code = 3
                else:
                    report["binary_sha256"] = hashlib.sha256(artifact.read_bytes()).hexdigest()
                    report["binary_size"] = artifact.stat().st_size
                    report["output_files"] = [
                        {"path": path.relative_to(source_root / "out").as_posix(), "size": path.stat().st_size,
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                        for path in sorted((source_root / "out").rglob("*")) if path.is_file()]
    report["exit_code"] = code
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if os.environ.get("GITHUB_ACTIONS") == "true" and args.build:
        summary = {key: report.get(key) for key in ("application_build", "exit_code", "duration_seconds",
                                                    "binary_sha256", "binary_size", "pinned",
                                                    "deterministic_flags")}
        summary["outputs"] = [f"{item['path']}={item['sha256']}" for item in report.get("output_files", [])][:12]
        summary["tools"] = {name: next(iter((info.get("version_output") or "").splitlines()), "")[:120]
                            for name, info in report["tools"].items() if info.get("available")}
        print(f"::notice title=baseline_probe::{json.dumps(summary, ensure_ascii=False)}")
    print(json.dumps({"report": str(output), "application_build": report["application_build"],
                      "baseline_approved": False, "exit_code": code}, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
