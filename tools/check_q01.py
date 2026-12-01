#!/usr/bin/env python3
"""Check Q01 definitions and keep the stage open while real hardware is missing.

Passing this check verifies records, not application acceptance/performance.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(root: Path) -> dict:
    policy = json.loads((root / 'docs/qualidade/criterios.json').read_text(encoding='utf-8'))
    if policy['schema_version'] != 1 or policy['stage'] != 'Q01':
        raise ValueError('Invalid Q01 schema/stage')
    manifest = json.loads((root / policy['corpus_manifest']).read_text(encoding='utf-8'))
    valid = [f for f in manifest['files'].values() if f['valid']]
    if sorted(f['layers'] for f in valid) != [30, 150, 400]:
        raise ValueError('Three required synthetic fixtures missing')
    if not (root / manifest['license_file']).is_file():
        raise ValueError('Fixture license missing')
    with (root / policy['critical_cases']).open(encoding='utf-8', newline='') as f:
        cases = list(csv.DictReader(f))
    if len(cases) < 20 or len({c['caso'] for c in cases}) != len(cases):
        raise ValueError('Critical cases missing/duplicated')
    audit = json.loads((root / 'docs/plano/auditoria.json').read_text(encoding='utf-8'))
    audit_ids = {r['id'] for r in audit['items']}
    with (root / 'docs/dependencias.csv').open(encoding='utf-8', newline='') as f:
        steps = list(csv.DictReader(f))
    step_ids = {s['etapa'] for s in steps}
    for c in cases:
        if not set(c['etapas'].split(';')) <= step_ids or not set(c['auditoria'].split(';')) <= audit_ids:
            raise ValueError(f'Case with unknown step/audit ID: {c["caso"]}')
        if any(not c[k].strip() for k in ('pre_condicao', 'passos', 'resultado_esperado')):
            raise ValueError('Empty case recipe')
    if policy['stable_release'] != {'known_S1': 0, 'known_S2': 0, 'mandatory_tests_pass_percent': 100, 'continuous_stress_hours': 24}:
        raise ValueError('Release gates relaxed')
    profiles = policy['hardware_profiles']
    if {p['id'] for p in profiles} != {'minimum', 'recommended'}:
        raise ValueError('Hardware profile definitions missing')
    blockers = []
    for profile in profiles:
        if not profile.get('record'):
            blockers.append(f"hardware_{profile['id']}: no Windows 10/11 reference record")
            continue
        path = (root / profile['record']).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise ValueError('Invalid hardware record path')
        observed = json.loads(path.read_text(encoding='utf-8-sig'))
        if observed.get('role') != profile['id'] + '-candidate':
            blockers.append(f"hardware_{profile['id']}: record role does not match reference profile")
        missing = [k for k in policy['hardware_record_fields'] if k not in observed]
        if missing:
            raise ValueError(f'Incomplete hardware record: {missing}')
        os_name = observed['os']['name']
        if observed.get('role') == 'ci-only' or observed['os'].get('product_type') != 1 or not any(
                target in os_name for target in ('Windows 10', 'Windows 11')):
            blockers.append(f"hardware_{profile['id']}: CI/server is not target acceptance hardware")
        if not observed.get('cpu') or not observed.get('gpus') or observed.get('ram_bytes', 0) <= 0 or not observed.get('disks'):
            blockers.append(f"hardware_{profile['id']}: incomplete observed components")
        if any(not g.get('driver_version') for g in observed.get('gpus', [])):
            blockers.append(f"hardware_{profile['id']}: GPU driver not recorded")
        if not observed['graphics_api'].get('opengl_version') or not observed['graphics_api'].get('renderer'):
            blockers.append(f"hardware_{profile['id']}: application GL observation missing")
        else:
            version = re.match(r'(\d+)\.(\d+)', observed['graphics_api']['opengl_version'])
            if not version or tuple(map(int, version.groups())) < (3, 2):
                blockers.append(f"hardware_{profile['id']}: OpenGL 3.2 candidate not observed")
            renderer = observed['graphics_api']['renderer'].lower()
            if any(software in renderer for software in ('llvmpipe', 'softpipe', 'gdi generic', 'software rasterizer')):
                blockers.append(f"hardware_{profile['id']}: software renderer does not qualify physical GPU")
        if any(observed['workload'].get(k) is None for k in ('backend', 'resolution', 'capture_mode', 'power_profile')):
            blockers.append(f"hardware_{profile['id']}: workload conditions missing")
        elif observed['workload']['power_profile'] == 'not_observed':
            blockers.append(f"hardware_{profile['id']}: power profile not observed")
    ready = not blockers
    step = next(s for s in steps if s['etapa'] == 'Q01')
    if step['status'] == 'concluido' and not ready:
        raise ValueError('Q01 marked complete without reference hardware evidence')
    return {'schema_version': 1, 'stage': 'Q01', 'definitions_valid': True,
            'critical_cases': len(cases), 'synthetic_models': len(valid),
            'invalid_inputs': len(manifest['files']) - len(valid), 'hardware_blockers': blockers,
            'q01_ready': ready, 'application_validated': False,
            'policy_sha256': hashlib.sha256((root / 'docs/qualidade/criterios.json').read_bytes()).hexdigest()}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--report', type=Path, default=ROOT / 'artifacts/q01-check.json')
    p.add_argument('--require-ready', action='store_true')
    args = p.parse_args()
    try:
        result = check(args.root)
    except (OSError, ValueError, KeyError) as ex:
        p.exit(1, f'Q01 check failed: {ex}\n')
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))
    return 1 if args.require_ready and not result['q01_ready'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
