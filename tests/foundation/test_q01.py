"""Corrupted inputs, overwrite protection and premature Q01 approval rejection."""
import contextlib
import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import q01_fixtures as fx
import check_q01 as quality
import fetch_q01_references as official
import license_audit as la


class CorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = fx.corpus()

    def test_all_invalid_corpus_inputs_are_rejected_by_structural_check(self):
        for name, (data, meta) in self.corpus.items():
            if not meta['valid']:
                with self.subTest(name=name), self.assertRaises((ValueError, KeyError)):
                    fx.inspect(data)

    def test_generated_bytes_match_reviewed_manifest(self):
        recorded = json.loads(fx.MANIFEST.read_text(encoding='utf-8'))
        self.assertEqual(fx.manifest_for(self.corpus), recorded)

    def test_generator_does_not_overwrite_an_existing_different_project(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'chibi-30.inx'
            target.write_bytes(b'project that must survive')
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                fx.main(['generate', '--output', directory])
            self.assertEqual(target.read_bytes(), b'project that must survive')


class QualityGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ['docs/qualidade/criterios.json', 'docs/plano/auditoria.json', 'docs/dependencias.csv',
                     'tests/fixtures/q01/manifest.json', 'tests/fixtures/q01/LICENSE',
                     'tests/casos/qualidade/casos-criticos.csv']:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)

    def test_definitions_pass_but_do_not_approve_missing_reference_hardware(self):
        report = quality.check(self.root)
        self.assertFalse(report['q01_ready'])
        self.assertEqual(len(report['hardware_blockers']), 2)

    def test_cannot_mark_q01_complete_with_missing_hardware(self):
        path = self.root / 'docs/dependencias.csv'
        with path.open(encoding='utf-8', newline='') as stream:
            reader = csv.DictReader(stream); fields = reader.fieldnames; rows = list(reader)
        next(r for r in rows if r['etapa'] == 'Q01')['status'] = 'concluido'
        with path.open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
        with self.assertRaisesRegex(ValueError, 'without reference hardware'):
            quality.check(self.root)

    def test_ci_server_inventory_does_not_qualify_as_desktop_reference(self):
        path = self.root / 'docs/qualidade/criterios.json'
        config = json.loads(path.read_text(encoding='utf-8'))
        record = {'role': 'ci-only', 'os': {'name': 'Windows Server 2022', 'product_type': 3},
                  'cpu': [{'name': 'CI processor'}], 'ram_bytes': 16 * 1024**3,
                  'gpus': [{'name': 'software renderer', 'driver_version': 'test'}],
                  'disks': [{'model': 'virtual'}], 'cameras': [], 'graphics_api': {}, 'workload': {}}
        (self.root / 'profile.json').write_text(json.dumps(record), encoding='utf-8')
        for profile in config['hardware_profiles']:
            profile['record'] = 'profile.json'
        path.write_text(json.dumps(config), encoding='utf-8')
        report = quality.check(self.root)
        self.assertFalse(report['q01_ready'])
        self.assertTrue(any('CI/server' in x for x in report['hardware_blockers']))


class ProvenanceTests(unittest.TestCase):
    def test_reference_download_rejects_wrong_bytes_and_removes_partial(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(official.urllib.request, 'urlopen',
                return_value=io.BytesIO(b'this is not the authorized model')):
            with self.assertRaisesRegex(ValueError, 'Invalid bytes/hash/magic'):
                official.fetch(Path(directory))
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_test_models_accept_approved_bsd_but_not_proposed_ftl(self):
        policy = {'teste_apenas': ['CC-BY-4.0'], 'aprovadas': ['BSD-2-Clause']}
        model = {'tipo': 'modelo-teste', 'licenca_concluida': 'BSD-2-Clause'}
        self.assertEqual(la.expected_status(model, policy), 'aprovado_teste')
        model['licenca_concluida'] = 'FTL'
        self.assertEqual(la.expected_status(model, policy), 'requer_decisao')


if __name__ == '__main__':
    unittest.main()
