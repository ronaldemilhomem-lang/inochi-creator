"""Export a synthetic UHD PSD and independently check the published bytes."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

from export_matrix import read_composite, verify_channels
from export_verified import verified_export


def scene():
    layers = []
    for i in range(12):
        x = (-23, 815, 1650, 2999)[i % 4]
        y = (-7, 577, 1540)[i // 4]
        w, h = 891 + i % 3, 633
        color = bytes((19*i, 245-15*i, 32+i, 255))
        stripe = bytes((200, 42+i, 85, 128))
        row = color * (w-80) + stripe * 80
        data = row * (h-1) + stripe * w
        layer = dict(name="Íris" if i in (1, 2) else f"Peça {i}", visible=i != 7,
                     opacity=192 if i % 3 == 1 else 255, blend="normal",
                     left=x, top=y, width=w, height=h, rgba=data.hex())
        if i in (0, 5, 11):
            left, top = x+32, y+49
            layer["mask"] = dict(left=left, top=top, width=201, height=151,
                                 right=left+201, bottom=top+151, defaultColor=255,
                                 rgba=("000000ff"*100 + "808080ff"*101)*151)
        layers.append(layer)
    return dict(width=3840, height=2160, layers=layers)


def reopen(path, doc):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    channels = verify_channels(path, doc)
    composite = read_composite(path, doc)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("O PSD mudou durante a leitura.")
    return dict(sha256=digest, size_bytes=path.stat().st_size, channels=channels,
                composite=composite, passed=channels["passed"] and composite["passed"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    doc = scene()
    path = out / "roundtrip-4k.psd"
    start = perf_counter()
    export = verified_export(doc, path)
    saved = perf_counter()
    check = reopen(path, doc)
    result = dict(width=doc["width"], height=doc["height"], layers=len(doc["layers"]),
                  export=export, reopened=check, export_verified_s=round(saved-start, 3),
                  reopen_s=round(perf_counter()-saved, 3),
                  passed=export["layer_exact"] and export["appearance"]["passed"] and check["passed"])
    (out / "roundtrip-4k.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
