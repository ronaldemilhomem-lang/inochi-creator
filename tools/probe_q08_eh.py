#!/usr/bin/env python3
"""Check catch identity AND retained stack/UAR detection; no suppression or skip."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "build/q08-eh-candidate")
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    exe = work / ("eh-probe.exe" if platform.system() == "Windows" else "eh-probe")
    env = {k: v for k, v in os.environ.items() if k not in ("ASAN_OPTIONS", "LSAN_OPTIONS", "LD_PRELOAD")}
    env["ASAN_OPTIONS"] = "detect_leaks=0:detect_stack_use_after_return=1:exitcode=86:symbolize=1"
    report = {"steps": {}, "failures": [], "source_sha256": hashlib.sha256(
        (ROOT / "tests/memoria/eh_catch_probe.d").read_bytes()).hexdigest()}

    def run(name: str, command: list[str]) -> tuple[int | None, str]:
        try:
            result = subprocess.run(command, cwd=work, env=env, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace", timeout=180)
            code, log = result.returncode, result.stdout + result.stderr
        except (OSError, subprocess.TimeoutExpired) as error:
            code, log = None, str(error)
        (work / f"{name}.log").write_text(log, encoding="utf-8")
        report["steps"][name] = {"command": command, "exit": code,
            "log_sha256": hashlib.sha256(log.encode("utf-8")).hexdigest()}
        print(f"--- {name}: exit={code} ---\n{log}", flush=True)
        return code, log

    run("compiler", ["ldc2", "--version"])
    code, _ = run("build", ["ldc2", "-release", "-O", "-g", "-fsanitize=address",
        str(ROOT / "tests/memoria/eh_catch_probe.d"), f"-of={exe}"])
    if code != 0:
        report["failures"].append("probe build")
    else:
        code, log = run("rethrow", [str(exe), "rethrow"])
        if code != 0 or "Q08_EH_IDENTITY_OK" not in log or "ERROR: AddressSanitizer:" in log:
            report["failures"].append("exception identity/rethrow")
        for mode, expected in (("overflow", "stack-buffer-overflow"), ("uar", "stack-use-after-return")):
            code, log = run(mode, [str(exe), mode])
            if code in (None, 0) or f"ERROR: AddressSanitizer: {expected}" not in log:
                report["failures"].append(f"positive control {mode}")
    report["result"] = "failed" if report["failures"] else "passed"
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report), flush=True)
    return int(bool(report["failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
