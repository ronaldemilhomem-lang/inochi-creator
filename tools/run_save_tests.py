#!/usr/bin/env python3
"""Test production save/close bodies and the image-error predicate in isolation."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def extract_function(source: str, name: str, indent: str = "") -> str:
    # These production functions use one-line declarations and a closing brace
    # at declaration indentation. Fail visibly if that source structure changes.
    header = re.search(rf"(?m)^{indent}(?:void|bool) {re.escape(name)}\([^\n]*\)\s*\{{", source)
    if header is None:
        raise ValueError(f"Function declaration not found: {name}")
    ending = re.search(rf"(?m)^{indent}\}}[ \t]*$", source[header.end():])
    if ending is None:
        raise ValueError(f"Function ending not found: {name}")
    return source[header.start():header.end() + ending.end()]


def extract_class(source: str, name: str) -> str:
    found = re.search(rf"(?ms)^class {re.escape(name)} \{{.*?^\}}[ \t]*$", source)
    if found is None:
        raise ValueError(f"Class not found: {name}")
    return found.group(0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--source-ref", help="Read production functions from an exact Git commit for reproduction")
    args = parser.parse_args()
    if args.source_ref and not re.fullmatch(r"[0-9a-f]{40}", args.source_ref):
        parser.error("source-ref precisa ser um SHA Git completo")
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    compiler = shutil.which("ldc2")
    if compiler is None:
        parser.exit(2, "ldc2 não encontrado no PATH\n")
    paths = ["source/creator/package.d", "source/creator/io/save.d", "source/creator/io/package.d",
             "source/creator/viewport/test/package.d", "source/creator/io/savejob.d"]
    raw_sources = {path: (subprocess.check_output(["git", "show", f"{args.source_ref}:{path}"], cwd=ROOT)
                          if args.source_ref else (ROOT / path).read_bytes()) for path in paths}
    sources = {path: raw.decode("utf-8") for path, raw in raw_sources.items()}
    template = (ROOT / "tests/foundation/save_contract.d.in").read_text(encoding="utf-8")
    generated = template.replace("@@SAVE_PROJECT@@", "\n\n".join(
        extract_function(sources[paths[0]], name) for name in ("incSaveProject", "incSaveStart", "incSaveWait",
                                                               "incSaveRunning", "incSaveUpdate", "incSaveFailed")))
    generated = generated.replace("@@SAVE_JOB@@", extract_class(sources[paths[4]], "SaveJob"))
    generated = generated.replace("@@SAVE_FILE@@", extract_function(sources[paths[1]], "incFileSave"))
    generated = generated.replace("@@SAVE_ON_CLOSE@@", extract_function(sources[paths[1]], "onClickYes", "    "))
    predicate = re.search(r'if\s*\((ex\.msg.*?)\)\s*\{', sources[paths[2]], re.S)
    if predicate is None:
        raise ValueError("Image exception condition not found")
    generated = generated.replace("@@IMAGE_ERROR@@", predicate.group(1))
    generated = generated.replace("@@TRACKING_SETTER@@", extract_function(sources[paths[3]], "incTestSetAdaptorOption"))
    generated = generated.replace("@@TRACKING_START@@", extract_function(sources[paths[3]], "incViewportTestPresent"))
    source = output / "save_contract.d"
    source.write_text(generated, encoding="utf-8")
    binary = output / ("save-contract-tests.exe" if platform.system() == "Windows" else "save-contract-tests")
    command = [compiler, "-unittest", "-main", "-boundscheck=on", f"-of={binary}", str(source),
               str(ROOT / "source/creator/io/safewrite.d"), str(ROOT / "source/creator/io/modeldata.d")]
    build = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=120)
    report = {"scope": "production save bodies, image predicate and tracking setup; serializer/UI/adaptor doubles; real filesystem",
              "editor_build": False, "command": command, "unittest_blocks": template.count("\nunittest {"),
              "source_ref": args.source_ref or "working_tree",
              "sources_sha256": {path: hashlib.sha256(raw_sources[path]).hexdigest() for path in paths},
              "build_exit_code": build.returncode}
    log = build.stdout + build.stderr
    code = build.returncode
    if code == 0:
        tests = subprocess.run([str(binary)], cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=60)
        code = tests.returncode
        log += tests.stdout + tests.stderr
        report["test_exit_code"] = code
        report["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
    (output / "save-tests.log").write_text(log, encoding="utf-8")
    (output / "save-tests.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(log)
    print(json.dumps(report))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
