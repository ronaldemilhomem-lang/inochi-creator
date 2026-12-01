#!/usr/bin/env python3
"""Compare output hashes of two or more baseline_probe reports (A05). Measures; never approves."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def compare(reports: list[dict]) -> dict:
    tables = [{item["path"]: item["sha256"] for item in report.get("output_files", [])} for report in reports]
    paths = sorted(set().union(*tables))
    files = []
    for path in paths:
        hashes = [table.get(path) for table in tables]
        state = "missing" if None in hashes else ("identical" if len(set(hashes)) == 1 else "different")
        files.append({"path": path, "state": state, "sha256": hashes})
    builds_ok = all(r.get("application_build") == "compiled" and r.get("exit_code") == 0 for r in reports)
    return {"schema_version": 1, "builds": len(reports), "all_builds_compiled": builds_ok,
            "bit_identical": builds_ok and bool(files) and all(f["state"] == "identical" for f in files),
            "files": files, "baseline_approved": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--label", default="")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--require-identical", action="store_true",
                        help="Falhar se os arquivos gerados não forem idênticos bit a bit")
    args = parser.parse_args(argv)
    if len(args.reports) < 2:
        parser.error("informe ao menos dois relatórios")
    result = compare([json.loads(p.read_text(encoding="utf-8")) for p in args.reports])
    result["label"] = args.label
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        short = {f["path"]: f["state"] for f in result["files"]}
        print(f"::notice title=compare_builds {args.label}::"
              + json.dumps({"all_builds_compiled": result["all_builds_compiled"],
                            "bit_identical": result["bit_identical"], "files": short}, ensure_ascii=False))
    print(text, end="")
    if not result["all_builds_compiled"]:
        return 1
    return 1 if args.require_identical and not result["bit_identical"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
