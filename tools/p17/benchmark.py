"""Round-trip synthetic 8-bit RGBA layers across PSD readers and writers."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
FIELDS = ("name", "left", "top", "width", "height", "opacity", "visible", "rgba")


def make_layer(name, left, top, width, height, opacity, visible, seed):
    pixels = bytearray()
    for row in range(height):
        for col in range(width):
            alpha = (col * 37 + row * 53 + seed) % 256
            if (col + row) % 7 == 0:
                alpha = 0  # Keep nonzero RGB here to detect loss of hidden pixel data.
            pixels.extend(((seed + col * 19) % 256, (seed + row * 11) % 256,
                           (seed + col + row * 13) % 256, alpha))
    return dict(name=name, left=left, top=top, width=width, height=height,
                opacity=opacity, visible=visible, rgba=pixels.hex())


def fixture(width, height, layers):
    composite = Image.new("RGBA", (width, height))
    for layer in reversed(layers):
        if not layer["visible"]:
            continue
        image = Image.frombytes("RGBA", (layer["width"], layer["height"]),
                                bytes.fromhex(layer["rgba"]))
        opacity = layer["opacity"]
        image.putalpha(image.getchannel("A").point([(x * opacity + 127) // 255 for x in range(256)]))
        composite.alpha_composite(image, dest=(layer["left"], layer["top"]))
    return dict(width=width, height=height, layers=layers, composite=composite.tobytes().hex())


def fixtures():
    return {
        "camadas": fixture(37, 29, [
            make_layer("Boca ação 日本語 🎭", 5, 4, 9, 7, 127, True, 43),
            make_layer("olho oculto", 3, 8, 8, 6, 204, False, 78),
            make_layer("base", 0, 0, 37, 29, 255, True, 10),
        ]),
        "limites": fixture(31, 17, [
            make_layer("à esquerda", -4, 2, 8, 7, 1, True, 37),
            make_layer("fora à direita", 33, 1, 1, 1, 255, True, 200),
            make_layer("duplicada", 30, -2, 2, 5, 0, True, 51),
            make_layer("duplicada", 7, 6, 4, 3, 254, False, 61),
        ]),
        "nome-longo": fixture(24, 20, [
            make_layer("Expressão " + "á日🎭" * 12, 2, 3, 4, 5, 200, True, 8),
            make_layer("1 pixel", 23, 19, 1, 1, 255, True, 30),
        ]),
    }


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def diff(expected, actual):
    differences = []
    for key in ("width", "height"):
        if expected[key] != actual[key]:
            differences.append(key)
    if len(expected["layers"]) != len(actual["layers"]):
        differences.append("layer_count")
    for index, (reference, candidate) in enumerate(zip(expected["layers"], actual["layers"])):
        for key in FIELDS:
            if reference[key] == candidate[key]:
                continue
            entry = f"layer[{index}].{key}"
            if key == "rgba" and len(reference[key]) == len(candidate[key]):
                wanted = bytes.fromhex(reference[key])
                found = bytes.fromhex(candidate[key])
                if all(wanted[i:i+4] == found[i:i+4] or wanted[i+3] == found[i+3] == 0
                       for i in range(0, len(wanted), 4)):
                    entry += ".only_transparent_rgb"
            differences.append(entry)
    return differences


def run(command):
    result = subprocess.run([str(arg) for arg in command], check=False,
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=60)
    if result.returncode:
        raise RuntimeError(f"exit {result.returncode}: {result.stderr[-1600:]}")
    return result.stdout


def composite_diff(reference, actual):
    expected = bytes.fromhex(reference)
    observed = bytes.fromhex(actual)
    if len(expected) != len(observed) or len(expected) % 4:
        raise ValueError("Dimensões incompatíveis na composição.")
    alpha_differences = 0
    color_differences = 0
    for index in range(0, len(expected), 4):
        alpha = expected[index + 3]
        alpha_differences += alpha != observed[index + 3]
        if alpha:
            color_differences += expected[index:index + 3] != observed[index:index + 3]
    return dict(pixels=len(expected) // 4, alpha_differences=alpha_differences,
                visible_rgb_differences=color_differences)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sdk", type=Path, help="binário compilado do adaptador PSD SDK")
    parser.add_argument("--gimp", action="store_true", help="usar GIMP 3 na sessão de vídeo atual")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    ag = ["node", HERE / "ag_adapter.cjs"]
    photoshop = [sys.executable, HERE / "photoshop_adapter.py"]
    writers = {"ag-psd": ag, "photoshopapi": photoshop}
    readers = dict(writers)
    if args.sdk:
        readers["psd-sdk"] = [args.sdk.resolve()]
    if args.gimp:
        readers["gimp"] = [sys.executable, HERE / "gimp_adapter.py"]
    rows = []
    composites = []
    for name, expected in fixtures().items():
        manifest = output / f"{name}.json"
        save(manifest, expected)
        for writer, command in writers.items():
            psd = output / f"{name}-{writer}.psd"
            try:
                run([*command, "write", manifest, psd])
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
                rows.append(dict(fixture=name, writer=writer, write_error=str(error)))
                continue
            preview = output / f"{name}-{writer}-composite.hex"
            try:
                run([*ag, "composite", psd, preview])
                composites.append(dict(fixture=name, writer=writer,
                                       **composite_diff(expected["composite"],
                                                        preview.read_text(encoding="ascii"))))
            except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as error:
                composites.append(dict(fixture=name, writer=writer, error=str(error)))
            for reader, command in readers.items():
                normalized = output / f"{name}-{writer}-{reader}.json"
                row = dict(fixture=name, writer=writer, reader=reader,
                           sha256=sha256(psd.read_bytes()).hexdigest())
                try:
                    run([*command, "read", psd, normalized])
                    row["differences"] = diff(expected, json.loads(normalized.read_text(encoding="utf-8")))
                except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as error:
                    row["read_error"] = str(error)
                rows.append(row)
    save(output / "report.json", dict(layers=rows, composite_read_by_ag_psd=composites))
    for row in rows:
        print(row)
    # Differences are evidence. A missing tool result is a failed run.
    if (any("differences" not in row for row in rows)
            or any("error" in preview for preview in composites)):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
