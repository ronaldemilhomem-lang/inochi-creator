#!/usr/bin/env python3
"""Inspect Inochi2D INP/INX files without rendering (Q01). Stdlib only.

Container (inochi2d 0.8.7, fmt/package.d and binfmt.d): magic "TRNSRTS\\0", uint32 BE JSON
length, JSON, "TEX_SECT", uint32 BE slot count, then per slot uint32 BE length, uint8
encoding and bytes; optional "EXT_SECT", uint32 BE count, then per section uint32 BE name
length, name, uint32 BE payload length and payload. Every length is bounds-checked, so a
truncated or inconsistent file is reported, never read past its end.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

MAGIC = b"TRNSRTS\0"
NO_TEXTURE = 0xFFFFFFFF  # slot vazio de Part (inochi2d 0.8.7)
TEX_SECTION = b"TEX_SECT"
EXT_SECTION = b"EXT_SECT"
ENCODINGS = {0: "PNG", 1: "TGA", 2: "BC7"}
DRAWABLE_TYPES = {"Part", "AnimatedPart", "MeshGroup"}


class InxError(ValueError):
    pass


class Reader:
    def __init__(self, data: bytes):
        self.data, self.offset = data, 0

    def take(self, size: int, what: str) -> bytes:
        if size < 0 or self.offset + size > len(self.data):
            raise InxError(f"{what}: {size} bytes pedidos no offset {self.offset}, arquivo tem {len(self.data)}")
        chunk = self.data[self.offset:self.offset + size]
        self.offset += size
        return chunk

    def u32(self, what: str) -> int:
        return struct.unpack(">I", self.take(4, what))[0]


def image_size(blob: bytes, encoding: int) -> tuple[int, int] | None:
    if blob[:8] == b"\x89PNG\r\n\x1a\n" and blob[12:16] == b"IHDR" and len(blob) >= 24:
        return struct.unpack(">II", blob[16:24])
    if encoding == 1 and len(blob) >= 18 and blob[2] in (2, 3, 10, 11):  # TGA: width/height LE at 12..15
        return struct.unpack("<HH", blob[12:16])
    return None


def walk(node: dict, depth: int, stats: dict) -> None:
    kind = node.get("type", "?")
    stats["node_types"][kind] = stats["node_types"].get(kind, 0) + 1
    stats["max_depth"] = max(stats["max_depth"], depth)
    mesh = node.get("mesh")
    if isinstance(mesh, dict):
        verts = mesh.get("verts") or []
        indices = mesh.get("indices") or []
        count = len(verts) // 2
        # Índice fora da faixa também é malha malformada: o renderer leria fora do buffer.
        if len(verts) % 2 or len(indices) % 3 or any(
                not isinstance(i, int) or i < 0 or i >= count for i in indices):
            stats["malformed_meshes"].append(node.get("name"))
        stats["vertices"] += len(verts) // 2
        stats["triangles"] += len(indices) // 3
        stats["max_vertices_per_mesh"] = max(stats["max_vertices_per_mesh"], len(verts) // 2)
        if mesh.get("grid_axes"):
            stats["grid_meshes"] += 1
    for slot in node.get("textures") or []:
        if isinstance(slot, int) and slot != NO_TEXTURE and not 0 <= slot < stats["texture_count"]:
            stats["invalid_texture_refs"].append(node.get("name"))
            break
    if kind in DRAWABLE_TYPES:
        stats["drawables"] += 1
        if node.get("masks"):
            stats["masked_drawables"] += 1
    for child in node.get("children") or []:
        walk(child, depth + 1, stats)


def inspect(data: bytes) -> dict:
    reader = Reader(data)
    if reader.take(8, "bytes mágicos") != MAGIC:
        raise InxError("bytes mágicos inválidos: não é INP/INX")
    payload = reader.take(reader.u32("tamanho do JSON"), "JSON do puppet")
    try:
        puppet = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InxError(f"JSON do puppet inválido: {exc}") from exc
    if reader.take(8, "seção de texturas") != TEX_SECTION:
        raise InxError("seção TEX_SECT ausente")
    textures = []
    for index in range(reader.u32("quantidade de texturas")):
        length = reader.u32(f"textura {index}: tamanho")
        encoding = reader.take(1, f"textura {index}: codificação")[0]
        blob = reader.take(length, f"textura {index}: dados")
        size = image_size(blob, encoding)
        textures.append({"slot": index, "encoding": ENCODINGS.get(encoding, f"desconhecida({encoding})"),
                         "bytes": length, "width": size[0] if size else None, "height": size[1] if size else None})
    extensions = []
    if len(data) - reader.offset >= 8 and data[reader.offset:reader.offset + 8] == EXT_SECTION:
        reader.take(8, "seção estendida")
        for index in range(reader.u32("quantidade de seções estendidas")):
            name = reader.take(reader.u32(f"extensão {index}: nome"), f"extensão {index}: nome").decode("utf-8", "replace")
            extensions.append({"name": name, "bytes": len(reader.take(reader.u32(f"extensão {name}: dados"), f"extensão {name}"))})
    trailing = len(data) - reader.offset
    stats = {"node_types": {}, "max_depth": 0, "vertices": 0, "triangles": 0, "max_vertices_per_mesh": 0,
             "drawables": 0, "masked_drawables": 0, "grid_meshes": 0, "malformed_meshes": [],
             "invalid_texture_refs": [], "texture_count": len(textures)}
    if isinstance(puppet.get("nodes"), dict):
        walk(puppet["nodes"], 0, stats)
    params = puppet.get("param") or []
    meta = puppet.get("meta") or {}
    widths = [t["width"] for t in textures if t["width"]]
    return {
        "schema_version": 1, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "meta": {key: meta[key].rstrip("\0") if isinstance(meta[key], str) else meta[key]
                 for key in ("name", "version", "rigger", "artist", "copyright", "licenseURL", "contact", "reference",
                             "preservePixels") if key in meta},
        "meta_nul_padded_fields": sorted(k for k, v in meta.items() if isinstance(v, str) and "\0" in v),
        "json_bytes": len(payload),
        "nodes": sum(stats["node_types"].values()), "node_types": dict(sorted(stats["node_types"].items())),
        "drawables": stats["drawables"], "masked_drawables": stats["masked_drawables"],
        "max_depth": stats["max_depth"], "vertices": stats["vertices"], "triangles": stats["triangles"],
        "max_vertices_per_mesh": stats["max_vertices_per_mesh"], "grid_meshes": stats["grid_meshes"],
        "malformed_meshes": stats["malformed_meshes"],
        "invalid_texture_refs": stats["invalid_texture_refs"],
        "parameters": len(params), "parameters_2d": sum(1 for p in params if p.get("is_vec2")),
        "bindings": sum(len(p.get("bindings") or []) for p in params),
        "automation": len(puppet.get("automation") or []),
        "animations": len(puppet.get("animations") or {}),
        "physics": {k: v for k, v in (puppet.get("physics") or {}).items() if isinstance(v, (int, float))},
        "textures": len(textures), "texture_max_width": max(widths) if widths else None,
        "texture_max_height": max((t["height"] for t in textures if t["height"]), default=None),
        "texture_encodings": sorted({t["encoding"] for t in textures}), "texture_slots": textures,
        "extensions": extensions, "trailing_bytes": trailing,
    }


def problems(report: dict) -> list[str]:
    """Contêiner legível, mas conteúdo que o editor não pode aceitar (malha ou textura inválida)."""
    found = []
    if report["malformed_meshes"]:
        found.append(f"malhas malformadas: {', '.join(map(str, report['malformed_meshes'][:5]))}")
    if report["invalid_texture_refs"]:
        found.append(f"referência a textura inexistente: {', '.join(map(str, report['invalid_texture_refs'][:5]))}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--summary", action="store_true", help="Omitir a lista de texturas")
    args = parser.parse_args(argv)
    results, code = [], 0
    for path in args.files:
        try:
            report = inspect(path.read_bytes())
            if args.summary:
                report.pop("texture_slots")
            found = problems(report)
            results.append({"file": path.name, "valid": not found, "problems": found, **report})
            code = 1 if found else code
        except (InxError, OSError) as exc:
            results.append({"file": path.name, "valid": False, "error": str(exc)})
            code = 1
    print(json.dumps(results if len(results) > 1 else results[0], ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
