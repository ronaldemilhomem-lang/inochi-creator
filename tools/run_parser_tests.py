#!/usr/bin/env python3
"""Compile and execute the real D codec parser and export timing independently of the graphical editor."""
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    output = ROOT / "artifacts"
    output.mkdir(exist_ok=True)
    compiler = shutil.which("ldc2")
    if not compiler:
        print("ldc2 não encontrado no PATH")
        return 2
    executable = output / ("codeclist-tests.exe" if platform.system() == "Windows" else "codeclist-tests")
    command = [compiler, "-unittest", "-main", "-boundscheck=on", f"-of={executable}",
               "source/creator/io/codeclist.d", "source/creator/io/exporttiming.d"]
    report = {"command": command, "editor_build": False}
    command.append("source/creator/io/ffmpegpath.d")
    build = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    report["build_exit_code"] = build.returncode
    logs = build.stdout + build.stderr
    code = build.returncode
    if code == 0:
        tests = subprocess.run([str(executable)], cwd=ROOT, capture_output=True, text=True, timeout=30)
        code = tests.returncode
        report["test_exit_code"] = code
        report["binary_sha256"] = hashlib.sha256(executable.read_bytes()).hexdigest()
        logs += tests.stdout + tests.stderr
    (output / "parser-tests.log").write_text(logs, encoding="utf-8")
    (output / "parser-tests.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(logs)
    print(json.dumps(report))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
