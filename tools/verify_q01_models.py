#!/usr/bin/env python3
"""Compile a test-only EGL host and check Q01 fixtures with the unmodified pinned SDK.

Linux/Mesa only. This is not an editor UI or Windows acceptance test.
From PR #2 (commit 9f6920e). Unification added --reference: the official fixtures pinned in
BASE.lock (Aka/Midori) go through the same load/save-copy/reload check after their SHA-256
is confirmed. The SDK host counts Part nodes only (MeshGroup excluded), unlike inx_inspect.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import q01_fixtures as fixtures
from pinned_deps import load_lock, fetch_one, git

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ('inochi2d', 'imagefmt', 'inmath', 'i2d-opengl', 'fghj', 'numem',
            'bcaa', 'mir-core', 'mir-algorithm', 'bindbc-loader')
VERSIONS = ('InDoesRender', 'GL_32', 'GL_ARB_gl_spirv', 'GL_KHR_blend_equation_advanced', 'GL_ARB_texture_filter_anisotropic')


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prepare-deps', action='store_true')
    p.add_argument('--compiler', default='ldc2')
    p.add_argument('--fixtures', type=Path, default=ROOT / 'artifacts/q01-fixtures')
    p.add_argument('--report', type=Path, default=ROOT / 'artifacts/q01-native.json')
    p.add_argument('--reference', type=Path, help='Pasta com os .inx oficiais do BASE.lock (test_fixtures)')
    args = p.parse_args()
    lock = load_lock(ROOT / 'BASE.lock')
    report = {'schema_version': 1, 'stage': 'Q01', 'host': sys.platform,
              'sdk_commit': next(d['commit'] for d in lock['dub_dependencies'] if d['name'] == 'inochi2d'),
              'editor_ui_validated': False, 'windows_validated': False, 'steps': [], 'models': [], 'result': 'failed'}
    log = []
    args.report.parent.mkdir(parents=True, exist_ok=True)
    def run(command: list[str], timeout: int, env=None):
        start = time.monotonic()
        r = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=timeout, env=env)
        output = r.stdout + r.stderr
        report['steps'].append({'command': command, 'exit_code': r.returncode,
                                'seconds': round(time.monotonic() - start, 3),
                                'output_sha256': hashlib.sha256(output.encode()).hexdigest()})
        log.append(json.dumps(command) + '\n' + output)
        if r.returncode:
            raise RuntimeError(f'Command failed ({r.returncode}): {command[0]}\n{output[-3000:]}')
        return r.stdout
    try:
        if not sys.platform.startswith('linux'):
            raise RuntimeError('EGL host is Linux-only; Windows acceptance remains separate')
        deps = {d['name']: d for d in lock['dub_dependencies']}
        report['dependencies'] = []
        for name in PACKAGES:
            dest = ROOT / '.deps' / name
            if args.prepare_deps:
                entry = fetch_one(deps[name], dest, False)
            else:
                if git(dest, 'rev-parse', 'HEAD') != deps[name]['commit'] or git(dest, 'status', '--porcelain'):
                    raise RuntimeError(f'Dependency not pristine/pinned: {name}')
                entry = {'name': name, 'actual_commit': deps[name]['commit'], 'status': 'verified_pristine'}
            report['dependencies'].append(entry)
        if report['sdk_commit'] != json.loads(fixtures.MANIFEST.read_text())['format_reference']['commit']:
            raise RuntimeError('Fixture schema/SDK revision mismatch')
        compiler = shutil.which(args.compiler)
        if not compiler:
            raise RuntimeError('LDC compiler not found')
        report['compiler'] = run([compiler, '--version'], 20).strip()
        exe = args.report.parent / 'q01-inspect-model'
        command = [compiler, '-i', '-of=' + str(exe), '-J' + str(ROOT / '.deps/inochi2d/shaders'),
                   str(ROOT / 'tests/fixtures/q01/inspect_model.d')]
        command += ['-d-version=' + v for v in VERSIONS]
        for name in PACKAGES:
            for suffix in ('', 'source', 'src'):
                directory = ROOT / '.deps' / name / suffix
                if directory.is_dir():
                    command.append('-I' + str(directory))
        run(command, 180)
        manifest = json.loads(fixtures.MANIFEST.read_text())
        for name, entry in manifest['files'].items():
            if not entry['valid']:
                continue
            source = args.fixtures / name
            if hashlib.sha256(source.read_bytes()).hexdigest() != entry['sha256']:
                raise RuntimeError(f'Input hash mismatch: {name}')
            target = args.report.parent / (source.stem + '-roundtrip.inx')
            if target.resolve() == source.resolve():
                raise RuntimeError('Roundtrip output must not replace input')
            stdout = run([str(exe), str(source), str(target)], 60,
                         dict(os.environ, LIBGL_ALWAYS_SOFTWARE='1'))
            payload = next(line[len('Q01_JSON='):] for line in stdout.splitlines() if line.startswith('Q01_JSON='))
            observed = json.loads(payload)
            for key in ('layers', 'vertices', 'triangles', 'parameters', 'textures'):
                if observed[key] != entry[key]:
                    raise RuntimeError(f'SDK count mismatch {name}: {key}')
            observed.update(file=name, input_sha256=entry['sha256'], output_sha256=hashlib.sha256(target.read_bytes()).hexdigest())
            report['models'].append(observed)
        if args.reference:
            official = {n: f for n, f in lock['test_fixtures']['files'].items() if n.endswith('.inx')}
            for name, entry in sorted(official.items()):
                source = args.reference / name
                if hashlib.sha256(source.read_bytes()).hexdigest() != entry['sha256']:
                    raise RuntimeError(f'Reference hash mismatch: {name}')
                target = args.report.parent / (source.stem + '-roundtrip.inx')
                stdout = run([str(exe), str(source), str(target)], 300,
                             dict(os.environ, LIBGL_ALWAYS_SOFTWARE='1'))
                observed = json.loads(next(line[len('Q01_JSON='):] for line in stdout.splitlines()
                                           if line.startswith('Q01_JSON=')))
                if hashlib.sha256(source.read_bytes()).hexdigest() != entry['sha256']:
                    raise RuntimeError(f'Reference changed during the check: {name}')
                observed.update(file=name, official=True, input_sha256=entry['sha256'],
                                output_sha256=hashlib.sha256(target.read_bytes()).hexdigest())
                report['models'].append(observed)
        report['result'] = 'passed_sdk_roundtrip_on_software_opengl'
    except (OSError, RuntimeError, ValueError, StopIteration, subprocess.TimeoutExpired) as ex:
        report['error'] = str(ex)
    args.report.with_suffix('.log').write_text('\n'.join(log), encoding='utf-8')
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'result': report['result'], 'models': len(report['models']), 'report': str(args.report), 'error': report.get('error')}))
    return 0 if report['result'].startswith('passed_') else 1


if __name__ == '__main__':
    raise SystemExit(main())
