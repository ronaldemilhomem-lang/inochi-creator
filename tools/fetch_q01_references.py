#!/usr/bin/env python3
"""Fetch the two CC-BY-4.0 Q01 fixtures already authorized/pinned in P01.

No registry, moving branch, executable or model from an unlisted source is used.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SIZES = {'Aka.inx': 17731911, 'Midori.inx': 20585829}


def fetch(output: Path) -> dict:
    entry = json.loads((ROOT / 'BASE.lock').read_text(encoding='utf-8'))['test_fixtures']
    if entry['source'] != 'https://github.com/Inochi2D/example-models' or entry['license'] != 'CC-BY-4.0':
        raise ValueError('Unreviewed fixture source/license')
    commit = entry['commit']
    if len(commit) != 40 or any(c not in '0123456789abcdef' for c in commit):
        raise ValueError('Unpinned reference commit')
    if set(entry['files']) != set(SIZES):
        raise ValueError('Unreviewed reference file set')
    output.mkdir(parents=True, exist_ok=True)
    report = {'schema_version': 1, 'source': entry['source'], 'commit': commit,
              'license': entry['license'], 'attribution': entry['attribution'],
              'files': [], 'result': 'failed', 'runtime_validated': False}
    for name, expected in entry['files'].items():
        target = output / name
        if target.exists():
            content = target.read_bytes()
            if len(content) != SIZES[name] or hashlib.sha256(content).hexdigest() != expected:
                raise ValueError(f'Refuses to overwrite a different existing file: {target}')
            action = 'verified_existing'
        else:
            url = f'https://media.githubusercontent.com/media/Inochi2D/example-models/{commit}/{name}'
            temporary = None
            try:
                with urllib.request.urlopen(url, timeout=30) as response, tempfile.NamedTemporaryFile(
                        prefix=name + '.', suffix='.part', dir=output, delete=False) as stream:
                    temporary = Path(stream.name)
                    h = hashlib.sha256(); length = 0; magic = b''
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        if not magic:
                            magic = chunk[:8]
                        length += len(chunk)
                        if length > SIZES[name]:
                            raise ValueError(f'Oversized response: {name}')
                        h.update(chunk); stream.write(chunk)
                if length != SIZES[name] or h.hexdigest() != expected or magic != b'TRNSRTS\0':
                    raise ValueError(f'Invalid bytes/hash/magic: {name}')
                temporary.replace(target); temporary = None
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            action = 'downloaded_and_verified'
        report['files'].append({'file': name, 'bytes': SIZES[name], 'sha256': expected, 'action': action})
    (output / 'ATTRIBUTION.md').write_text(
        '# Modelos oficiais de teste\n\nAka e Midori: design e rigging de seagetch.\n\n'
        f"Fonte: {entry['source']}/tree/{commit}\n\n"
        'Licença: CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/\n\n'
        'Arquivos baixados sem alteração. Somente testes; não incluídos no instalador.\n', encoding='utf-8')
    report['result'] = 'downloaded_and_verified'
    return report


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=ROOT / 'artifacts/q01-reference')
    p.add_argument('--report', type=Path, default=ROOT / 'artifacts/q01-references.json')
    args = p.parse_args()
    try:
        report = fetch(args.output); code = 0
    except (ValueError, OSError, urllib.error.URLError) as ex:
        report = {'schema_version': 1, 'result': 'failed', 'error': str(ex), 'runtime_validated': False}; code = 1
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
