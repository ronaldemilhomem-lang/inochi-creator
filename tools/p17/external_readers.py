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
from gimp_preview import compose_gimp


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


def expected_mask(layer):
    """GIMP stores a layer-sized mask. Project the PSD rectangle into that space."""
    mask = layer["mask"]
    width, height = layer["width"], layer["height"]
    gray = np.full((height, width), mask["defaultColor"], dtype=np.uint8)
    raw = np.frombuffer(bytes.fromhex(mask["rgba"]), dtype=np.uint8)
    values = raw.reshape(mask["height"], mask["width"], 4)[:, :, 0]
    x, y = mask["left"] - layer["left"], mask["top"] - layer["top"]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(width, x + mask["width"]), min(height, y + mask["height"])
    if x0 < x1 and y0 < y1:
        gray[y0:y1, x0:x1] = values[y0-y:y1-y, x0-x:x1-x]
    return dict(width=width, height=height, enabled=True, gray=gray.tobytes().hex())


def compare_tree(expected, actual):
    """Compare the exported back-first tree with GIMP's front-first tree."""
    differences = [k for k in ("width", "height") if expected[k] != actual[k]]
    renamed = []
    counts = dict(groups=0, hidden_groups=0, rasters=0, masks=0)

    def walk(wanted, found, parent):
        if len(wanted) != len(found):
            differences.append(parent + ".count")
        names = [item["name"] for item in wanted]
        for i, (ref, got) in enumerate(zip(reversed(wanted), found)):
            path = f"{parent}[{i}]"
            if ref["name"] != got["name"]:
                if names.count(ref["name"]) > 1 and got["name"] == ref["name"] + " #1":
                    renamed.append(dict(path=path, original=ref["name"], observed=got["name"]))
                else:
                    differences.append(path + ".name")
            keys = ["visible", "opacity"]
            if ("children" in ref) != ("children" in got):
                differences.append(path + ".type")
                continue
            if "children" in ref:
                counts["groups"] += 1
                counts["hidden_groups"] += int(not ref["visible"])
                walk(ref["children"], got["children"], path + ".children")
            else:
                counts["rasters"] += 1
                keys.extend(("left", "top", "width", "height", "rgba"))
            differences.extend(path + "." + k for k in keys if ref[k] != got[k])
            if "mask" in ref:
                counts["masks"] += 1
                if got.get("mask") != expected_mask(ref):
                    differences.append(path + ".mask")
            elif "mask" in got:
                differences.append(path + ".unexpected_mask")

    walk(expected["layers"], actual["layers"], "layers")
    return dict(**counts, duplicate_renames=renamed, differences=differences,
                exact=not differences and not renamed)


def projection_metrics(expected, actual, *, swatches=False):
    pixels = bytes.fromhex(actual["projection"])
    metrics = appearance_metrics(expected, pixels)
    metrics["sha256"] = sha256(pixels).hexdigest()
    alpha = np.frombuffer(pixels, dtype="u1")[3::4].astype(np.int16)
    metrics["alpha_max_delta"] = int(np.abs(alpha - np.frombuffer(expected, dtype="u1")[3::4]).max())
    if swatches:
        if (actual["width"], actual["height"]) != (3, 1) or len(actual["layers"]) != 4:
            raise ValueError("Controle de modos de mistura incompatível.")
        samples = {}
        for i, name in enumerate(("multiply", "screen", "hue")):
            layer = actual["layers"][2-i]
            ref, got = expected[4*i:4*i+4], pixels[4*i:4*i+4]
            samples[name] = dict(mode=layer["mode"], blend_space=layer["blend_space"],
                                 composite_space=layer["composite_space"],
                                 expected=list(ref), observed=list(got), exact=ref == got)
        metrics["swatches"] = samples
    return metrics


def gimp(path, doc, expected, *, tree, output_png):
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "layers.json"
        subprocess.run([sys.executable, str(Path(__file__).with_name("gimp_adapter.py")),
                        "read", str(path), str(output)], timeout=60, check=True)
        actual = json.loads(output.read_text(encoding="utf-8"))
        report = compare_tree(doc, actual) if tree else compare_layers(doc, actual)
        report["render"] = projection_metrics(expected, actual, swatches=path.name == "preview-blends.psd")
        preview = compose_gimp((doc["width"], doc["height"]), doc["layers"], bottom_first=tree)
        report["gimp_preview"] = projection_metrics(
            preview.tobytes(), actual, swatches=path.name == "preview-blends.psd")
        output_png.parent.mkdir(parents=True, exist_ok=True)
        preview.save(output_png, format="PNG")
        return report


def cases(root):
    for name in ("camadas", "limites", "nome-longo"):
        doc = json.loads((root / "flat" / (name + ".json")).read_text(encoding="utf-8"))
        for writer in ("ag-psd", "photoshopapi"):
            yield root / "flat" / f"{name}-{writer}.psd", bytes.fromhex(doc["composite"]), doc
    for name, doc in documents(root):
        image = compose((doc["width"], doc["height"]), doc["layers"], bottom_first=True)
        yield root / "verified" / f"{name}.psd", image.tobytes(), doc


def render_summary(rows, key="render"):
    """Report strict visual parity independently from the structural checks."""
    renders = [row["gimp"][key] for row in rows if "gimp" in row]
    matched = sum(r["passed"] for r in renders)
    return dict(checked=len(renders), matched=matched,
                passed=len(renders) == 14 and matched == len(renders))


def within_render_baseline(filename, render):
    """Only tolerate the specific GIMP 3.0.4 deviations measured in the pilot."""
    if filename == "verified/preview-blends.psd":
        samples = render["swatches"]
        hue = samples["hue"]
        return (samples["multiply"]["exact"] and samples["screen"]["exact"]
                and (hue["exact"] or (hue["mode"] == "lch-hue"
                     and hue["observed"] == [255, 133, 83, 255])))
    alpha_counts = {"flat/camadas-ag-psd.psd": 5, "flat/camadas-photoshopapi.psd": 5,
                    "verified/camadas.psd": 5, "verified/preview-normal.psd": 1,
                    "verified/advanced-mask.psd": 1}
    return (render["alpha_differences"] <= alpha_counts.get(filename, 0)
            and render["alpha_max_delta"] <= 1 and render["background_rgb_max_delta"] <= 1
            and render["opaque_rgb_differences"] == 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--gimp", action="store_true")
    args = parser.parse_args()
    versions = {tool: subprocess.check_output([tool, "--version"], text=True, timeout=20).splitlines()[0]
                for tool in (["magick", "gimp"] if args.gimp else ["magick"])}
    rows = []
    for path, expected, doc in cases(args.root):
        digest = sha256(path.read_bytes()).hexdigest()
        row = dict(file=path.relative_to(args.root).as_posix(), sha256=digest)
        rows.append(row)
        try:
            row["direct8"] = magick(path, expected, 8)
            row["rounded16"] = magick(path, expected, 16)
            if args.gimp:
                png = Path("gimp-previews") / path.parent.name / path.with_suffix(".png").name
                row["gimp"] = gimp(path, doc, expected, tree=path.parent.name == "verified",
                                   output_png=args.root / png)
                row["gimp"]["preview_png"] = png.as_posix()
            row["passed"] = (row["rounded16"]["passed"] and not row.get("gimp", {}).get("differences")
                             and digest == sha256(path.read_bytes()).hexdigest())
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            row.update(passed=False, error=str(exc))
    passed = (len(rows) == 14 and all(r["passed"] for r in rows)
              and (not args.gimp or sum("gimp" in r for r in rows) == 14))
    report = dict(versions=versions, files=rows, gimp_requested=args.gimp, passed=passed)
    if args.gimp:
        report["gimp_render"] = render_summary(rows)
        report["gimp_preview"] = render_summary(rows, "gimp_preview")
        passed = passed and report["gimp_preview"]["passed"]
        # Keep measured incompatibilities visible. Fail CI on new discrepancies.
        for row in rows:
            if "gimp" not in row:
                continue
            render = row["gimp"]["render"]
            compatible = within_render_baseline(row["file"], render)
            row["within_render_baseline"] = compatible
            row["passed"] = row["passed"] and compatible and row["gimp"]["gimp_preview"]["passed"]
            passed = passed and compatible
        report["passed"] = passed
    (args.root / "external-readers.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
