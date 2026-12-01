#!/usr/bin/env python3
"""Repeat one LDC invocation and count distinct object outputs (A05, A04-REPRO-01).

Compiles the sources of one fixed dependency (.deps/<pacote>/source) the way DUB does
for a library (all modules in one ldc2 call, -lib) or one module per call (--per-module),
N times, and reports how many distinct object hashes appear per module. It measures the
compiler; it does not change the build.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RELEASE_FLAGS = ["-release", "-enable-inlining", "-Hkeep-all-bodies", "-O3", "-w"]


def run(package: str, imports: list[str], runs: int, per_module: bool, deps_dir: Path) -> dict:
    source = deps_dir / package / "source"
    files = sorted(str(p) for p in source.rglob("*.d"))
    include = [f"-I{source}"] + [f"-I{deps_dir / name / 'source'}" for name in imports]
    counts: dict[str, dict[str, int]] = {}
    with tempfile.TemporaryDirectory() as temp:
        for index in range(runs):
            out = Path(temp) / str(index)
            out.mkdir()
            if per_module:
                for file in files:
                    subprocess.run(["ldc2", *RELEASE_FLAGS, *include, "-c", file, f"-od={out}", "-oq"],
                                   check=True, capture_output=True)
            else:
                subprocess.run(["ldc2", *RELEASE_FLAGS, *include, *files, "-lib", "-oq",
                                f"-od={out}", f"-of={out / 'lib.a'}"], check=True, capture_output=True)
                subprocess.run(["ar", "x", "lib.a"], cwd=out, check=True)
            for obj in sorted(out.glob("*.o")):
                digest = hashlib.sha256(obj.read_bytes()).hexdigest()[:16]
                counts.setdefault(obj.name, {}).setdefault(digest, 0)
                counts[obj.name][digest] += 1
            shutil.rmtree(out)
    unstable = {name: hashes for name, hashes in counts.items() if len(hashes) > 1}
    return {"package": package, "mode": "per_module" if per_module else "multi_module_lib",
            "runs": runs, "modules": len(counts), "unstable_modules": unstable,
            "deterministic": not unstable}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package")
    parser.add_argument("--import", dest="imports", action="append", default=[],
                        help="Outro pacote de .deps necessário nos imports")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--per-module", action="store_true")
    parser.add_argument("--deps-dir", type=Path, default=ROOT / ".deps")
    args = parser.parse_args(argv)
    if shutil.which("ldc2") is None:
        parser.exit(2, "ldc2 não encontrado no PATH\n")
    result = run(args.package, args.imports, args.runs, args.per_module, args.deps_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
