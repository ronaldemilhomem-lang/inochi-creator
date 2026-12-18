"""P17. Make a separate, layer-preserving copy with raster masks baked into alpha."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "p17"))
from export_verified import adapter, verified_export, validate_manifest, MAX_PIXELS
from export_matrix import verify_channels, read_composite
from preflight import inspect, Limits
from preview import compose


def eligible(report):
    if report["status"] != "incompativel_legado" or report["issues"]:
        return False
    header = report["header"]
    pixels = header["width"] * header["height"]
    masks = 0
    for layer in report["layers"]:
        ids = {c["id"] for c in layer["channels"]}
        mask = layer.get("mask")
        if (layer["group_type"] or layer["blend"] != "norm" or
                set(layer["tags"]) - {"luni", "lyid"} or
                layer["name"] in ("</Layer set>", "</Layer group>") or
                ids != ({-2, -1, 0, 1, 2} if mask else {-1, 0, 1, 2}) or
                any(i["code"] not in ("CANAIS", "MASCARA") for i in layer["issues"])):
            return False
        pixels += layer["width"] * layer["height"]
        if mask:
            pixels += mask["width"] * mask["height"]
            masks += 1
    return masks > 0 and pixels <= MAX_PIXELS


def bake(layer):
    result = layer.copy()
    mask = result.pop("mask", None)
    if not mask:
        return result
    w, h = layer["width"], layer["height"]
    x, y = mask["left"] - layer["left"], mask["top"] - layer["top"]
    mw, mh = mask["width"], mask["height"]
    coverage = np.full((h, w), mask["defaultColor"], dtype=np.uint16)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x+mw), min(h, y+mh)
    if x0 < x1 and y0 < y1:
        gray = np.frombuffer(bytes.fromhex(mask["rgba"]), np.uint8).reshape(mh, mw, 4)
        coverage[y0:y1, x0:x1] = gray[y0-y:y1-y, x0-x:x1-x, 0]
    rgba = np.frombuffer(bytes.fromhex(layer["rgba"]), np.uint8).reshape(h, w, 4).copy()
    rgba[:, :, 3] = rgba[:, :, 3] * coverage // 255
    result["rgba"] = rgba.tobytes().hex()
    return result


def expected(doc):
    layers = []
    for item in reversed(doc["layers"]):
        row = {k: item[k] for k in ("name", "left", "top", "width", "height", "opacity", "visible")}
        row["sha256"] = sha256(bytes.fromhex(item["rgba"])).hexdigest().upper()
        layers.append(row)
    return dict(width=doc["width"], height=doc["height"], layers=layers)


def convert(source, target, reader):
    if target.exists():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        work = Path(folder)
        original, manifest, staged = work/"input.psd", work/"doc.json", work/"copy.psd"
        with source.open("rb") as stream:
            data = stream.read(64*1024*1024+1)
        if len(data) > 64*1024*1024:
            raise ValueError("Arquivo maior que 64 MiB.")
        original.write_bytes(data)
        report = inspect(original, Limits(layer_pixels=MAX_PIXELS, canvas_pixels=MAX_PIXELS),
                         hash_channels=True)
        if not eligible(report):
            raise ValueError("Esperadas camadas RGBA normais com máscaras raster simples.")
        adapter("read", original, manifest)
        doc = json.loads(manifest.read_text(encoding="utf-8"))
        doc.pop("composite")
        validate_manifest(doc)
        if any(doc[k] != report["header"][k] for k in ("width", "height")):
            raise ValueError("Tela divergente.")
        for layer, record in zip(doc["layers"], report["layers"], strict=True):
            if layer["blend"] != "normal" or any(layer[k] != record[k] for k in ("name", "opacity", "visible")):
                raise ValueError("Metadados divergentes.")
        channels = verify_channels(original, doc)
        copy = dict(doc, layers=[bake(layer) for layer in doc["layers"]])
        size = doc["width"], doc["height"]
        if compose(size, doc["layers"], bottom_first=True).tobytes() != compose(
                size, copy["layers"], bottom_first=True).tobytes():
            raise ValueError("A aplicação das máscaras alterou a aparência.")
        result = verified_export(copy, staged)
        if result["preflight"] != "candidato_legado" or not read_composite(staged, copy)["passed"]:
            raise ValueError("Cópia incompatível.")
        verify_channels(staged, copy)
        digest = sha256(staged.read_bytes()).hexdigest()
        run = subprocess.run([str(reader.resolve()), str(staged)], capture_output=True,
                             timeout=60, check=True)
        if json.loads(run.stdout) != expected(copy) or sha256(staged.read_bytes()).hexdigest() != digest:
            raise ValueError("Leitura pelo psd-d divergente.")
        os.link(staged, target)
        return dict(source_sha256=sha256(data).hexdigest(), copy_sha256=digest,
                    layers=len(copy["layers"]), masks_baked=channels["masks"],
                    native_exact=True, appearance_exact_before_export=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "target", "reader"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--apply-masks", action="store_true", required=True,
                        help="Aplica máscaras ao alfa da cópia. Elas deixam de ser editáveis na cópia.")
    print(json.dumps(convert(**{k: v for k, v in vars(parser.parse_args()).items() if k != "apply_masks"})))
