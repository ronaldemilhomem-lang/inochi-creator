#!/usr/bin/env python3
"""P04: corpus of test images for automatic mesh generation. Stdlib only, deterministic.

Each image is an RGBA PNG whose alpha channel holds one hard case for a mesh generator: convex and
concave shapes, holes, islands, an island inside a hole, thin strokes, soft alpha, isolated noise,
an empty and a full image, a tiny image and a large one. `generate` writes the PNGs and
`check` compares them with tests/fixtures/p04/manifest.json.

`modelos` writes the alpha of the albedo texture of every Part of real models (.inx, TGA
slots), one PNG per slot, with a manifest of node names, sizes and pixel hashes. Used with the
Aka and Midori fixtures (CC BY 4.0, test only, never committed).

The recorded identity is the SHA-256 of the pixels (size + alpha rows), not of the PNG bytes:
zlib versions compress the same pixels differently (Windows CI 47217611036). The pixels avoid
libm differences: distances use math.sqrt (correctly rounded) and star vertices are rounded.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests/fixtures/p04/manifest.json"
COLOR = (200, 120, 80)


def png(width: int, height: int, alpha: list[bytes]) -> bytes:
    """RGBA PNG with a constant color and the given alpha rows (filter 0, zlib level 9)."""
    raw = bytearray()
    for row in alpha:
        pixels = bytearray(bytes(COLOR) + b"\0") * width
        pixels[3::4] = row
        raw.append(0)
        raw += pixels

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def raster(width: int, height: int, inside) -> list[bytes]:
    """Alpha per pixel center: inside(x, y) returns 0..255."""
    return [bytes(inside(x + 0.5, y + 0.5) for x in range(width)) for y in range(height)]


def disk(cx, cy, r):
    return lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def star(cx, cy, outer, inner, points=5):
    vertices = []
    for i in range(points * 2):
        angle = math.pi / points * i - math.pi / 2
        radius = outer if i % 2 == 0 else inner
        vertices.append((round(cx + radius * math.cos(angle), 6), round(cy + radius * math.sin(angle), 6)))
    return polygon(vertices)


def polygon(vertices):
    def inside(x, y):
        hit = False
        j = len(vertices) - 1
        for i, (xi, yi) in enumerate(vertices):
            xj, yj = vertices[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                hit = not hit
            j = i
        return hit
    return inside


def solid(test):
    return lambda x, y: 255 if test(x, y) else 0


def lcg(seed: int):
    state = seed
    while True:
        state = (1103515245 * state + 12345) % 2**31
        yield state


def noise_alpha(width, height, density, seed, base):
    rows = [bytearray(raster(width, height, base)[y]) for y in range(height)]
    numbers = lcg(seed)
    for y in range(height):
        for x in range(width):
            if next(numbers) % 10000 < density * 10000:
                rows[y][x] = 255
    return [bytes(r) for r in rows]


def thin(x, y):
    frame = (40 <= x <= 472 and 40 <= y <= 472) and not (43 <= x <= 469 and 43 <= y <= 469)
    diagonal = abs((x - 60) - (y - 60)) <= 1.0 and 60 <= x <= 452
    return frame or diagonal


CASES = {
    "convexo": ("Disco (r = 180): caso fácil, contorno convexo.", 512, 512, lambda w, h: raster(w, h, solid(disk(256, 256, 180)))),
    "concavo": ("Estrela de 5 pontas: concavidades fundas.", 512, 512, lambda w, h: raster(w, h, solid(star(256, 256, 230, 90)))),
    "anel": ("Anel (r 200 com buraco r 90): a malha não pode cobrir o buraco.", 512, 512,
             lambda w, h: raster(w, h, solid(lambda x, y: disk(256, 256, 200)(x, y) and not disk(256, 256, 90)(x, y)))),
    "ilhas": ("Três discos separados: componentes desconexos.", 512, 512,
              lambda w, h: raster(w, h, solid(lambda x, y: disk(120, 140, 70)(x, y) or disk(380, 160, 90)(x, y) or disk(250, 400, 45)(x, y)))),
    "buraco_com_ilha": ("Anel com um disco dentro do buraco.", 512, 512,
                        lambda w, h: raster(w, h, solid(lambda x, y: (disk(256, 256, 220)(x, y) and not disk(256, 256, 130)(x, y)) or disk(256, 256, 55)(x, y)))),
    "borda_fina": ("Moldura de 3 px e diagonal de 2 px: bordas finas.", 512, 512, lambda w, h: raster(w, h, solid(thin))),
    "alfa_suave": ("Disco com alfa caindo de 255 a 0 até r = 230: transparência parcial.", 512, 512,
                   lambda w, h: raster(w, h, lambda x, y: max(0, min(255, int(255 * (1 - math.sqrt((x - 256) ** 2 + (y - 256) ** 2) / 230)))))),
    "ruido": ("Disco com 2% de pixels opacos isolados ao redor: ruído.", 512, 512,
              lambda w, h: noise_alpha(w, h, 0.02, 20261203, solid(disk(256, 256, 150)))),
    "cheio": ("Imagem toda opaca.", 512, 512, lambda w, h: raster(w, h, lambda x, y: 255)),
    "vazio": ("Imagem toda transparente: caso extremo.", 512, 512, lambda w, h: raster(w, h, lambda x, y: 0)),
    "minusculo": ("8x8 com um quadrado opaco 4x4.", 8, 8, lambda w, h: raster(w, h, solid(lambda x, y: 2 <= x < 6 and 2 <= y < 6))),
    "grande": ("Estrela em 2048x2048: tempo.", 2048, 2048, lambda w, h: raster(w, h, solid(star(1024, 1024, 960, 380)))),
}


def generate(output: Path, only: list[str] | None = None) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, (description, width, height, build) in CASES.items():
        if only and name not in only:
            continue
        alpha = build(width, height)
        data = png(width, height, alpha)
        (output / f"{name}.png").write_bytes(data)
        pixels = struct.pack(">II", width, height) + b"".join(alpha)
        files[f"{name}.png"] = {"descricao": description, "largura": width, "altura": height,
                                "sha256_pixels": hashlib.sha256(pixels).hexdigest()}
    return files


def model_textures(inx: Path) -> list[dict]:
    """Albedo texture (textures[0]) of each Part of an INX, one entry per slot used."""
    sys.path.insert(0, str(ROOT / "tools"))
    import a06_roundtrip
    import inx_inspect
    reader = inx_inspect.Reader(inx.read_bytes())
    reader.take(8, "magic")
    puppet = json.loads(reader.take(reader.u32("json"), "json"))
    decoded = a06_roundtrip.decoded_textures(inx)
    names: dict[int, list[str]] = {}
    pending = [puppet.get("nodes") or {}]
    while pending:
        node = pending.pop()
        refs = node.get("textures")
        if node.get("type") == "Part" and isinstance(refs, list) and refs and isinstance(refs[0], int) \
                and 0 <= refs[0] < len(decoded):
            names.setdefault(refs[0], []).append(str(node.get("name", "")))
        pending.extend(node.get("children") or [])
    entries = []
    for slot in sorted(names):
        blob = decoded[slot]
        if blob is None:
            raise ValueError(f"{inx.name}: slot {slot} não é TGA de 24/32 bits")
        width, height, size = struct.unpack("<HHB", blob[:5])
        pixels = blob[5:]
        alpha = pixels[3::4] if size == 4 else bytes([255]) * (width * height)
        entries.append({"modelo": inx.stem, "slot": slot, "nos": sorted(names[slot]), "largura": width, "altura": height,
                        "alpha": alpha})
    return entries


def write_models(inx_files: list[Path], output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    for inx in inx_files:
        for entry in model_textures(inx):
            width, height, alpha = entry.pop("largura"), entry.pop("altura"), entry.pop("alpha")
            rows = [alpha[y * width:(y + 1) * width] for y in range(height)]
            name = f"{entry['modelo']}-{entry['slot']:03d}.png"
            (output / name).write_bytes(png(width, height, rows))
            opaque = sum(1 for a in alpha if a >= 15)
            files[name] = {**entry, "largura": width, "altura": height, "pixels_opacos": opaque,
                           "sha256_pixels": hashlib.sha256(struct.pack(">II", width, height) + alpha).hexdigest()}
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("generate", "check", "record", "modelos"))
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/p04-corpus")
    parser.add_argument("--inx", type=Path, action="append", default=[], help="modelos: arquivos .inx")
    args = parser.parse_args(argv)
    if args.command == "modelos":
        files = write_models(args.inx, args.output)
        report = {"schema_version": 1, "modelos": [p.name for p in args.inx], "imagens": len(files), "files": files}
        (args.output / "manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"imagens": len(files), "pixels": sum(f["largura"] * f["altura"] for f in files.values()),
                          "maior": max(((f["largura"], f["altura"]) for f in files.values()), default=None)}))
        return 0 if files else 1
    files = generate(args.output)
    if args.command == "record":
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps({"schema_version": 1, "gerador": "tools/p04_corpus.py", "files": files},
                                       ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    elif args.command == "check":
        expected = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
        wrong = sorted(n for n in set(files) | set(expected)
                       if files.get(n, {}).get("sha256_pixels") != expected.get(n, {}).get("sha256_pixels"))
        print(json.dumps({"imagens": len(files), "divergentes": wrong}, ensure_ascii=False))
        return 1 if wrong else 0
    print(json.dumps({n: f["sha256_pixels"][:12] for n, f in files.items()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
