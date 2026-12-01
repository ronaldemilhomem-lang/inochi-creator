#!/usr/bin/env python3
"""Verify test fixtures against BASE.lock and protect the originals (Q01/A06). Stdlib only."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parents[1]


def verify(directory: Path, lock: dict, protect: bool) -> dict:
    spec = lock["test_fixtures"]
    files = []
    for name, expected in sorted(spec["files"].items()):
        path = directory / name
        entry = {"file": name, "expected_sha256": expected["sha256"], "expected_bytes": expected["bytes"]}
        if not path.is_file():
            entry["state"] = "missing"
        else:
            data = path.read_bytes()
            entry["bytes"], entry["sha256"] = len(data), hashlib.sha256(data).hexdigest()
            entry["state"] = "verified" if (entry["sha256"], entry["bytes"]) == (expected["sha256"], expected["bytes"]) else "mismatch"
            if data.startswith(b"version https://git-lfs"):
                entry["state"] = "lfs_pointer_not_downloaded"
            if protect and entry["state"] == "verified":
                os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
                entry["read_only"] = True
        files.append(entry)
    return {"schema_version": 1, "source": spec["source"], "commit": spec["commit"], "license": spec["license"],
            "attribution": spec["attribution"], "files": files,
            "all_verified": all(f["state"] == "verified" for f in files)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Checkout de example-models na revisão fixada")
    parser.add_argument("--lock", type=Path, default=ROOT / "BASE.lock")
    parser.add_argument("--protect", action="store_true", help="Deixar as cópias conferidas somente leitura")
    args = parser.parse_args(argv)
    report = verify(args.directory, json.loads(args.lock.read_text(encoding="utf-8")), args.protect)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print("::notice title=fixtures::" + json.dumps({f["file"]: f["state"] for f in report["files"]}))
    return 0 if report["all_verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
