#!/usr/bin/env python3
"""Deterministic Q01 INX test corpus; stdlib only, no editor/export implementation.

Container/schema reference: Inochi2D v0.8.7 at the SHA in BASE.lock, fmt/package.d,
core/nodes, core/meshdata.d and core/param. Generated files are synthetic test
data, never user projects. Native SDK parsing is a separate verification.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'tests/fixtures/q01/manifest.json'
MAGIC = b'TRNSRTS\0'
NO_TEXTURE = 0xffffffff
SPECS = [('chibi-30', 30, 0.44), ('anime-150', 150, 0.24), ('assimetrico-400', 400, 0.29)]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encoded(data: object) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def pack_model(model: dict, textures: list[bytes]) -> bytes:
    text = encoded(model)
    return MAGIC + struct.pack('>I', len(text)) + text + b'TEX_SECT' + struct.pack('>I', len(textures)) + b''.join(
        struct.pack('>IB', len(tex), 1) + tex for tex in textures)


def unpack_model(data: bytes) -> tuple[dict, list[bytes]]:
    """Bounded structural check for this corpus; not a replacement for the SDK loader."""
    if len(data) > 32 * 1024 * 1024 or len(data) < 24 or data[:8] != MAGIC:
        raise ValueError('cabecalho/tamanho invalido')
    length = struct.unpack_from('>I', data, 8)[0]
    pos = 12 + length
    if pos + 12 > len(data) or data[pos:pos + 8] != b'TEX_SECT':
        raise ValueError('JSON truncado ou secao ausente')
    model = json.loads(data[12:pos], parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    count = struct.unpack_from('>I', data, pos + 8)[0]
    if count > 1024:
        raise ValueError('contagem excessiva')
    pos += 12
    textures = []
    for _ in range(count):
        if pos + 5 > len(data):
            raise ValueError('slot truncado')
        size, kind = struct.unpack_from('>IB', data, pos)
        pos += 5
        if size > 65536 or pos + size > len(data) or kind != 1:
            raise ValueError('textura invalida/truncada')
        textures.append(data[pos:pos + size])
        pos += size
    if pos != len(data):
        raise ValueError('bytes restantes inesperados')
    return model, textures


def tga(index: int, shape: str) -> bytes:
    # Uncompressed BGRA, top-left origin. No zlib/version/timestamp dependency.
    header = struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, 64, 64, 32, 0x28)
    pixels = bytearray()
    for y in range(64):
        for x in range(64):
            r2 = (x - 31.5) ** 2 + (y - 31.5) ** 2
            inside = (4 <= x < 60 and 4 <= y < 60)
            if shape == 'ellipse':
                inside = ((x - 31.5) / 29) ** 2 + ((y - 31.5) / 30) ** 2 < 1
            elif shape == 'hole':
                inside = inside and not (20 <= x < 44 and 20 <= y < 44)
            elif shape == 'islands':
                inside = (4 <= x < 25 or 39 <= x < 60) and 8 <= y < 56
            elif shape == 'thin':
                inside = 30 <= x < 34 and 2 <= y < 62
            color = (45 + index * 29 % 180, 40 + index * 47 % 180, 50 + index * 67 % 180)
            if shape == 'ellipse' and r2 < 120 and y < 35:
                color = (240, 216, 176)
            alpha = (128 if x in (4, 59) or y in (4, 59) else 255) if inside else 0
            pixels.extend((color[2], color[1], color[0], alpha))
    return header + pixels


def mesh(shape: str) -> dict:
    if shape == 'hole':
        points = [(0, 0), (64, 0), (64, 64), (0, 64), (20, 20), (44, 20), (44, 44), (20, 44)]
        indices = [0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7]
    elif shape == 'islands':
        points = [(0, 0), (25, 0), (25, 64), (0, 64), (39, 0), (64, 0), (64, 64), (39, 64)]
        indices = [0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]
    else:
        left, right = (30, 34) if shape == 'thin' else (0, 64)
        points = [(left, 0), (right, 0), (right, 64), (left, 64)]
        indices = [0, 1, 2, 0, 2, 3]
    return {'verts': [v for p in points for v in p], 'uvs': [v / 64 for p in points for v in p],
            'indices': indices, 'origin': [32, 32]}


def node(uuid: int, name: str, x: float, y: float, scale: float = 1) -> dict:
    return {'uuid': uuid, 'name': name, 'type': 'Node', 'enabled': True, 'zsort': 0,
            'transform': {'trans': [x, y, 0], 'rot': [0, 0, 0], 'scale': [scale, scale]},
            'lockToRoot': False, 'children': []}


def make_model(identifier: str, layers: int, head_ratio: float) -> tuple[dict, list[bytes]]:
    root = node(1, 'Q01_' + identifier, 0, 0)
    groups = [node(10 + i, name, 0, 0) for i, name in enumerate(['Corpo', 'Rosto', 'Cabelo', 'Detalhes'])]
    root['children'] = groups
    textures = []
    for i in range(layers):
        shape = ['hole', 'islands', 'thin'][i - layers + 3] if i >= layers - 3 else ('ellipse' if i % 3 == 0 else 'rect')
        if i == 0:
            x, y, scale = 0, -180, head_ratio * 8
        elif i == 1:
            x, y, scale = 0, 85, (1 - head_ratio) * 5
        else:
            x = ((i * 37) % 340) - 170
            y = ((i * 61) % 620) - 280
            if identifier.startswith('assimetrico'):
                x += 47 if i % 2 else -12
            scale = 0.25 + (i % 5) * 0.12
        part = node(1000 + i, f'{i:03}_' + ('Cabeça' if i == 0 else 'Tronco' if i == 1 else shape), x, y, scale)
        part.update(type='Part', mesh=mesh(shape), textures=[len(textures), NO_TEXTURE, NO_TEXTURE],
                    blend_mode='Normal', tint=[1, 1, 1], screenTint=[0, 0, 0], emissionStrength=1,
                    mask_threshold=0.5, opacity=0.65 if i % 13 == 0 else 1)
        groups[i % len(groups)]['children'].append(part)
        textures.append(tga(i, shape))
    parameters = []
    for i, target in enumerate(['transform.t.x', 'transform.t.y', 'opacity']):
        values = [-24, 0, 24] if i < 2 else [0.2, 0.6, 1]
        parameters.append({'uuid': 100000 + i, 'name': ['Teste_X', 'Teste_Y', 'Teste_Opacidade'][i],
                           'is_vec2': False, 'min': [-1, -1], 'max': [1, 1], 'defaults': [0, 0],
                           'axis_points': [[0, 0.5, 1], [0]], 'bindings': [
                               {'node': 1000 + i, 'param_name': target, 'values': [[v] for v in values],
                                'isSet': [[True], [True], [True]], 'interpolate_mode': 'Linear'}]})
    return {'meta': {'name': 'Q01 ' + identifier, 'version': '0.8.7', 'artist': 'InochiVTuber contributors',
                     'rigger': 'Gerador procedural Q01', 'copyright': 'Copyright (c) 2026, InochiVTuber contributors',
                     'licenseURL': 'https://opensource.org/license/bsd-2-clause'},
            'physics': {'pixelsPerMeter': 1000, 'gravity': 9.8}, 'nodes': root, 'param': parameters,
            'groups': [], 'automation': [], 'animations': {}}, textures


def parts(model: dict) -> list[dict]:
    out, pending = [], [model['nodes']]
    while pending:
        n = pending.pop()
        if n['type'] == 'Part':
            out.append(n)
        pending.extend(n.get('children', []))
    return out


def inspect(data: bytes) -> dict:
    model, textures = unpack_model(data)
    vertices = triangles = 0
    ids = set()
    for p in parts(model):
        if p['uuid'] in ids:
            raise ValueError('UUID duplicado')
        ids.add(p['uuid'])
        m = p['mesh']; n = len(m['verts']) // 2
        if len(m['verts']) % 2 or len(m['uvs']) != len(m['verts']) or len(m['indices']) % 3:
            raise ValueError('dimensoes invalidas da malha')
        if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in m['verts'] + m['uvs']):
            raise ValueError('coordenada nao finita')
        if any(not isinstance(i, int) or i < 0 or i >= n for i in m['indices']):
            raise ValueError('indice de malha invalido')
        if p['textures'][0] >= len(textures):
            raise ValueError('referencia de textura invalida')
        vertices += n; triangles += len(m['indices']) // 3
    return {'layers': len(ids), 'vertices': vertices, 'triangles': triangles,
            'parameters': len(model['param']), 'textures': len(textures), 'texture_size': [64, 64],
            'head_ratio_design': next(r for name, _, r in SPECS if name == model['meta']['name'][4:])}


def corpus() -> dict[str, tuple[bytes, dict]]:
    result = {}
    for identifier, layers, ratio in SPECS:
        m, tex = make_model(identifier, layers, ratio)
        data = pack_model(m, tex)
        result[identifier + '.inx'] = (data, {'valid': True, **inspect(data)})
    base, textures = make_model(*SPECS[0])
    good = result['chibi-30.inx'][0]
    mutations = {'invalid-empty.inx': b'', 'invalid-magic.inx': b'BADMAGIC' + good[8:100],
                 'invalid-json-length.inx': MAGIC + struct.pack('>I', 0xffffffff) + b'{}',
                 'invalid-json.inx': MAGIC + struct.pack('>I', 1) + b'{' + b'TEX_SECT' + struct.pack('>I', 0),
                 'invalid-texture-truncated.inx': good[:-17]}
    bad = copy.deepcopy(base); parts(bad)[0]['mesh']['indices'][0] = 65535
    mutations['invalid-mesh-index.inx'] = pack_model(bad, textures)
    bad = copy.deepcopy(base); parts(bad)[0]['textures'][0] = 65534
    mutations['invalid-texture-reference.inx'] = pack_model(bad, textures)
    for filename, data in mutations.items():
        result[filename] = (data, {'valid': False, 'expected': 'reject_without_project_loss',
                                 'sdk_behavior': 'not_asserted; A06/Q06 must record observed behavior'})
    return result


def manifest_for(files: dict) -> dict:
    return {'schema_version': 1, 'stage': 'Q01', 'generator': 'tools/q01_fixtures.py',
            'format_reference': {'repository': 'Inochi2D/inochi2d', 'commit': 'e2235f6f29688d4013a0eec116a37ec8af8f1fb5'},
            'license': 'BSD-2-Clause', 'license_file': 'tests/fixtures/q01/LICENSE',
            'scope': 'synthetic procedural fixtures; not benchmarks of real character complexity or approved UI/render',
            'files': {name: {'sha256': digest(data), 'bytes': len(data), **meta} for name, (data, meta) in files.items()}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['generate', 'check'])
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/q01-fixtures')
    parser.add_argument('--write-manifest', action='store_true', help='Regenerate reviewed test-data hashes')
    args = parser.parse_args(argv)
    files = corpus(); manifest = manifest_for(files)
    if args.write_manifest:
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    if not MANIFEST.is_file() or json.loads(MANIFEST.read_text(encoding='utf-8')) != manifest:
        parser.exit(1, 'Manifesto diverge do gerador; revisar antes de atualizar hashes.\n')
    if args.command == 'generate':
        args.output.mkdir(parents=True, exist_ok=True)
        for name, (data, _) in files.items():
            path = args.output / name
            if path.exists() and path.read_bytes() != data:
                parser.exit(1, f'Recusa sobrescrever arquivo diferente: {path}\n')
            path.write_bytes(data)
    else:
        for name, (data, _) in files.items():
            path = args.output / name
            if not path.is_file() or path.read_bytes() != data:
                parser.exit(1, f'Fixture ausente ou alterada: {path}\n')
    print(json.dumps({'fixtures': len(files), 'valid_models': 3, 'invalid_inputs': 7,
                      'manifest_sha256': digest(MANIFEST.read_bytes()), 'application_validated': False}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
