#!/usr/bin/env python3
"""P04: quality metrics of automatic meshes and the run of the editor's original generators. Stdlib only.

Metrics, for a mesh in pixel coordinates over an RGBA image (alpha threshold 15, as the editor):
- validity: index count multiple of 3, indices in range, degenerate triangles (repeated index or
  area < 1e-6 px^2), duplicated vertices, vertices outside the image;
- coverage: fraction of opaque pixels whose center falls inside some triangle;
- spill: fraction of the pixels covered by the mesh that are transparent (mesh over holes,
  concavities or empty space);
- overlap: covered pixels that fall inside more than one triangle;
- shape: median minimum angle and fraction of triangles with a minimum angle below 20 degrees;
- deformation: interior vertices (used, and on no boundary edge, i.e. an edge of exactly one
  triangle) and the longest triangle edge in pixels.

`original` runs the editor's two generators (contour and grid, default settings) through the
automation build, one process per image, and writes the meshes and their metrics.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ALPHA_THRESHOLD = 15
THIN_ANGLE = 20.0
PROCESSORS = ("contorno", "grade")


def read_png_alpha(path: Path) -> tuple[int, int, bytes]:
    """Width, height and alpha bytes (row-major) of an 8-bit RGBA or gray+alpha PNG."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path.name}: não é PNG")
    pos, idat, header = 8, bytearray(), None
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    width, height, depth, color, _c, _f, interlace = header
    channels = {6: 4, 4: 2}.get(color)
    if depth != 8 or channels is None or interlace:
        raise ValueError(f"{path.name}: só PNG de 8 bits RGBA ou cinza+alfa sem entrelaçamento")
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    previous = bytearray(stride)
    alpha = bytearray()
    for y in range(height):
        start = y * (stride + 1)
        kind, row = raw[start], bytearray(raw[start + 1:start + 1 + stride])
        for i in range(stride):
            left = row[i - channels] if i >= channels else 0
            up = previous[i]
            corner = previous[i - channels] if i >= channels else 0
            if kind == 1:
                row[i] = (row[i] + left) & 0xFF
            elif kind == 2:
                row[i] = (row[i] + up) & 0xFF
            elif kind == 3:
                row[i] = (row[i] + (left + up) // 2) & 0xFF
            elif kind == 4:
                p = left + up - corner
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - corner)
                row[i] = (row[i] + (left if pa <= pb and pa <= pc else up if pb <= pc else corner)) & 0xFF
        alpha += row[channels - 1::channels]
        previous = row
    return width, height, bytes(alpha)


def min_angle(a, b, c) -> float:
    def angle(p, q, r):
        v1, v2 = (q[0] - p[0], q[1] - p[1]), (r[0] - p[0], r[1] - p[1])
        n1, n2 = math.hypot(*v1), math.hypot(*v2)
        if n1 == 0 or n2 == 0:
            return 0.0
        return math.degrees(math.acos(max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))))
    return min(angle(a, b, c), angle(b, c, a), angle(c, a, b))


def edge_function(p, q, px: float, py: float):
    """Edge function of the pixel center (px, py) against p->q. Near zero, the float result can
    have the wrong sign (CI: a center 5.7e-14 off a shared edge counted in both triangles), so
    it is recomputed exactly: floats are exact rationals."""
    w = (q[0] - p[0]) * (py - p[1]) - (q[1] - p[1]) * (px - p[0])
    if abs(w) > 1e-6:
        return w
    p0, p1, q0, q1 = (Fraction(v) for v in (p[0], p[1], q[0], q[1]))
    return (q0 - p0) * (Fraction(py) - p1) - (q1 - p1) * (Fraction(px) - p0)


def inside(w: float, p, q) -> bool:
    """Edge test with a top-left style tie rule: a pixel center exactly on an edge shared by two
    triangles counts for only one of them (they traverse the edge in opposite directions)."""
    if w != 0:
        return w > 0
    dx, dy = q[0] - p[0], q[1] - p[1]
    return dy > 0 or (dy == 0 and dx < 0)


def metrics(width: int, height: int, alpha: bytes, vertices: list, indices: list) -> dict:
    opaque = sum(1 for a in alpha if a >= ALPHA_THRESHOLD)
    result = {"vertices": len(vertices), "triangulos": len(indices) // 3, "pixels_opacos": opaque}
    in_range = len(indices) % 3 == 0 and all(isinstance(i, int) and 0 <= i < len(vertices) for i in indices)
    result["indices_validos"] = in_range
    keys = {(round(v[0], 6), round(v[1], 6)) for v in vertices}
    result["vertices_duplicados"] = len(vertices) - len(keys)
    result["vertices_fora_da_imagem"] = sum(1 for x, y in vertices if not (-0.5 <= x <= width + 0.5 and -0.5 <= y <= height + 0.5))
    if not in_range:
        return result
    counts = bytearray(width * height)
    degenerate, angles = 0, []
    for t in range(0, len(indices) - 2, 3):
        i, j, k = indices[t:t + 3]
        a, b, c = vertices[i], vertices[j], vertices[k]
        area2 = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if len({i, j, k}) < 3 or abs(area2) < 2e-6:
            degenerate += 1
            continue
        angles.append(min_angle(a, b, c))
        if area2 < 0:  # mesma orientação para todos, para a regra de borda abaixo valer
            b, c = c, b
        x0, x1 = max(0, math.floor(min(a[0], b[0], c[0]))), min(width - 1, math.ceil(max(a[0], b[0], c[0])))
        y0, y1 = max(0, math.floor(min(a[1], b[1], c[1]))), min(height - 1, math.ceil(max(a[1], b[1], c[1])))
        for y in range(y0, y1 + 1):
            py = y + 0.5
            for x in range(x0, x1 + 1):
                px = x + 0.5
                if inside(edge_function(a, b, px, py), a, b) and inside(edge_function(b, c, px, py), b, c) \
                        and inside(edge_function(c, a, px, py), c, a):
                    index = y * width + x
                    if counts[index] < 255:
                        counts[index] += 1
    edges: dict[tuple[int, int], int] = {}
    longest = 0.0
    for t in range(0, len(indices) - 2, 3):
        tri = indices[t:t + 3]
        if len(set(tri)) < 3:
            continue
        for u, v in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            edge = (min(u, v), max(u, v))
            edges[edge] = edges.get(edge, 0) + 1
            dx, dy = vertices[u][0] - vertices[v][0], vertices[u][1] - vertices[v][1]
            longest = max(longest, math.sqrt(dx * dx + dy * dy))
    used = {v for edge in edges for v in edge}
    boundary = {v for edge, n in edges.items() if n == 1 for v in edge}
    covered = [i for i, n in enumerate(counts) if n]
    opaque_covered = sum(1 for i in covered if alpha[i] >= ALPHA_THRESHOLD)
    angles.sort()
    result.update({
        "degenerados": degenerate,
        "cobertura": round(opaque_covered / opaque, 4) if opaque else None,
        "sobra": round((len(covered) - opaque_covered) / len(covered), 4) if covered else None,
        "pixels_sobrepostos": sum(1 for n in counts if n > 1),
        "angulo_minimo_mediano": round(angles[len(angles) // 2], 2) if angles else None,
        "fracao_angulo_menor_20": round(sum(1 for x in angles if x < THIN_ANGLE) / len(angles), 4) if angles else None,
        "vertices_internos": len(used - boundary),
        "aresta_maxima": round(longest, 2) if edges else None,
    })
    return result


def run_original(app: Path, exe: str, images: list[Path], work: Path, timeout: float, xvfb: bool) -> list[dict]:
    import a06_roundtrip as roundtrip
    rows = []
    for image in images:
        folder = work / image.stem
        outputs = {p: folder / f"{p}.json" for p in PROCESSORS}
        folder.mkdir(parents=True)
        run = roundtrip.run_script(app, exe, folder / "processo", [
            {"acao": "automalha", "imagem": str(image), "processador": p, "saida": str(outputs[p])} for p in PROCESSORS],
            timeout, xvfb)
        width, height, alpha = read_png_alpha(image)
        steps = [s for s in run["passos"] if s.get("acao") == "automalha"]
        for index, (name, output) in enumerate(outputs.items()):
            step = steps[index] if index < len(steps) else {}
            row = {"imagem": image.name, "gerador": f"original-{name}", "ok": bool(step.get("ok")),
                   "erro": step.get("excecao"), "processo": {k: run[k] for k in ("exit_code", "timeout", "concluido", "crashdumps")}}
            if row["ok"] and output.is_file():
                mesh = json.loads(output.read_text(encoding="utf-8"))
                row["tempo_ms"] = round(mesh["tempo_ms"], 2)
                row.update(metrics(width, height, alpha, mesh["vertices"], mesh["indices"]))
            rows.append(row)
            print(json.dumps({k: row.get(k) for k in ("imagem", "gerador", "ok", "triangulos", "cobertura", "sobra", "tempo_ms")},
                             ensure_ascii=False), flush=True)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("original",))
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--exe", default="inochi-creator-automacao.exe" if os.name == "nt" else "inochi-creator-automacao")
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--mesa", action="store_true")
    parser.add_argument("--xvfb", action="store_true")
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    import a06_open_models as opener
    # Caminhos absolutos: o editor roda com a pasta do programa como diretório atual (CI 47225235199).
    images = sorted(p.resolve() for p in args.corpus.glob("*.png"))
    with tempfile.TemporaryDirectory(prefix="ivt-p04-") as temp:
        work = Path(temp)
        if os.name == "nt":
            app_info = opener.prepare_app(args.out_dir, work, args.mesa, exe=args.exe)
        else:
            shutil.copytree(args.out_dir, work / "app")
            app_info = {"executable": args.exe, "gl_backend": "Xvfb" if args.xvfb else "GL do sistema"}
        rows = run_original(work / "app", args.exe, images, work / "malhas", args.timeout, args.xvfb)
    report = {"schema_version": 1, "stage": "P04", "app": app_info, "limiar_alfa": ALPHA_THRESHOLD,
              "imagens": [i.name for i in images], "resultados": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    failed = [f"{r['imagem']}/{r['gerador']}" for r in rows
              if r["processo"]["timeout"] or r["processo"]["crashdumps"] or r["processo"]["exit_code"] not in (0,)]
    errors = sorted({r["erro"] for r in rows if r.get("erro")})
    print("::notice title=p04_original::" + json.dumps({"execucoes": len(rows), "ok": sum(r["ok"] for r in rows),
                                                        "processos_com_falha": failed, "erros": errors[:5]}, ensure_ascii=False))
    # Todo gerador precisa rodar em toda imagem; um passo que falha reprova (o CI 47225235199
    # ficou verde com 0/24 passos ok).
    return 0 if rows and all(r["ok"] for r in rows) and not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
