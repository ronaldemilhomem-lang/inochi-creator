"""Read generated P17 PSDs with ImageMagick 7 and optionally GIMP 3."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

from benchmark import diff
from export_matrix import documents
from export_verified import appearance_metrics
from preview import compose


def rounded_rgba(raw):
    """Convert MSB Q16 to nearest RGBA8 without overflowing uint16."""
    return ((np.frombuffer(raw, dtype=">u2").astype(np.uint32) + 128) // 257).astype("u1").tobytes()


def magick(path, expected, depth):
    raw = subprocess.check_output(["magick", str(path.resolve()) + "[0]", "-depth", str(depth),
                                   "-endian", "MSB", "rgba:-"], timeout=30)
    return appearance_metrics(expected, rounded_rgba(raw) if depth == 16 else raw)


def compare_layers(expected, actual):
    differences = diff(expected, actual)
    names = [layer["name"] for layer in expected["layers"]]
    renamed = []
    for i, layer in enumerate(actual["layers"]):
        if i >= len(names):
            break
        key = f"layer[{i}].name"
        if (key in differences and names.count(names[i]) > 1
                and layer["name"] == names[i] + " #1"):
            renamed.append(dict(index=i, original=names[i], observed=layer["name"]))
            differences.remove(key)
    return dict(duplicate_renames=renamed, differences=differences, exact=not differences and not renamed)


def gimp(path, doc):
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "layers.json"
        subprocess.run([sys.executable, str(Path(__file__).with_name("gimp_adapter.py")),
                        "read", str(path), str(output)], timeout=60, check=True)
        actual = json.loads(output.read_text(encoding="utf-8"))
        if doc is None:
            return actual
        return compare_layers(doc, actual)


def cases(root):
    for name in ("camadas", "limites", "nome-longo"):
        doc = json.loads((root / "flat" / (name + ".json")).read_text(encoding="utf-8"))
        for writer in ("ag-psd", "photoshopapi"):
            yield root / "flat" / f"{name}-{writer}.psd", bytes.fromhex(doc["composite"]), doc
    for name, doc in documents(root):
        image = compose((doc["width"], doc["height"]), doc["layers"], bottom_first=True)
        yield root / "verified" / f"{name}.psd", image.tobytes(), None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--gimp", action="store_true")
    args = parser.parse_args()
    versions = {tool: subprocess.check_output([tool, "--version"], text=True, timeout=20).splitlines()[0]
                for tool in (["magick", "gimp"] if args.gimp else ["magick"])}
    rows = []
    for path, expected, flat in cases(args.root):
        digest = sha256(path.read_bytes()).hexdigest()
        row = dict(file=path.relative_to(args.root).as_posix(), sha256=digest)
        rows.append(row)
        try:
            row["direct8"] = magick(path, expected, 8)
            row["rounded16"] = magick(path, expected, 16)
            if args.gimp:
                row["gimp"] = gimp(path, flat)
            row["passed"] = (row["rounded16"]["passed"] and not row.get("gimp", {}).get("differences")
                             and digest == sha256(path.read_bytes()).hexdigest())
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            row.update(passed=False, error=str(exc))
    passed = (len(rows) == 14 and all(r["passed"] for r in rows)
              and (not args.gimp or sum("gimp" in r for r in rows) == 14))
    report = dict(versions=versions, files=rows, gimp_requested=args.gimp, passed=passed)
    (args.root / "external-readers.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
