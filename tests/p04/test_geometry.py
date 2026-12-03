"""Independent controls for the P04 research oracle and bounded protocol."""
import copy
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p04_geometry as geometry
import p04_meshes as campaign


class GeometryControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {c["id"]: c for c in campaign.load_corpus()["cases"]}

    def square(self):
        return {"vertices": [[8,8],[56,8],[56,56],[8,56]], "triangles": [[0,1,2],[0,2,3]]}

    def test_analytic_mask_and_area_of_square(self):
        self.assertEqual(sum(geometry.alpha_mask(self.cases['PM01'])), 2304)
        self.assertTrue(geometry.validate_mesh(self.cases['PM01'], self.square())["valid"])

    def test_hole_is_not_filled_by_outer_square(self):
        self.assertEqual(sum(geometry.alpha_mask(self.cases['PM03'])), 2048)
        result = geometry.validate_mesh(self.cases['PM03'], self.square())
        self.assertIn('area_mismatch', result['errors'])
        self.assertEqual(result['mask_mismatches'], 256)

    def test_two_islands_remain_disconnected(self):
        mesh = {'vertices': [[4,8],[24,8],[24,28],[4,28],[40,36],[60,36],[60,56],[40,56]],
                'triangles': [[0,1,2],[0,2,3],[4,5,6],[4,6,7]]}
        self.assertTrue(geometry.validate_mesh(self.cases['PM04'], mesh)['valid'])
        mesh['triangles'].append([1,4,7])
        self.assertFalse(geometry.validate_mesh(self.cases['PM04'], mesh)['valid'])

    def test_missing_triangle_is_detected(self):
        mesh = self.square(); mesh['triangles'].pop()
        result = geometry.validate_mesh(self.cases['PM01'], mesh)
        self.assertIn('area_mismatch', result['errors'])
        self.assertEqual(result['mask_mismatches'], 1128)  # Shared diagonal pixels belong to the surviving triangle.

    def test_equal_area_does_not_hide_overlap_and_gap(self):
        mesh = self.square(); mesh['triangles'] = [[0,1,2],[0,1,2]]
        result = geometry.validate_mesh(self.cases['PM01'], mesh)
        self.assertNotIn('area_mismatch', result['errors'])
        self.assertIn('duplicate_triangle', result['errors'])
        self.assertIn('overlapping_interiors', result['errors'])
        self.assertIn('pixel_coverage_mismatch', result['errors'])

    def test_degenerate_triangle_and_bad_indices(self):
        mesh = self.square(); mesh['triangles'] = [[0,1,1]]
        self.assertIn('degenerate_triangle', geometry.validate_mesh(self.cases['PM01'], mesh)['errors'])
        for value in [4, -1, True, 1.5]:
            mesh['triangles'] = [[0,1,value]]
            self.assertEqual(geometry.validate_mesh(self.cases['PM01'], mesh)['errors'], ['invalid_index'])

    def test_nonfinite_result_is_rejected(self):
        mesh = self.square(); mesh['vertices'][0][0] = float('nan')
        self.assertIn('invalid_or_nonfinite_vertex', geometry.validate_mesh(self.cases['PM01'], mesh)['errors'])

    def test_required_interior_vertex_cannot_disappear(self):
        mesh = {'vertices': [[8,8],[56,8],[32,56]], 'triangles': [[0,1,2]]}
        result = geometry.validate_mesh(self.cases['PM10'], mesh)
        self.assertIn('missing_required_interior_sample', result['errors'])
        self.assertNotIn('area_mismatch', result['errors'])

    def test_enclosing_face_over_internal_faces_is_detected_even_with_same_mask(self):
        mesh = {'vertices': [[8,8],[56,8],[32,56],[32,24]],
                'triangles': [[0,2,3],[0,1,3],[2,3,1]]}
        self.assertTrue(geometry.validate_mesh(self.cases['PM10'], mesh)['valid'])
        mesh['triangles'].append([2,0,1])
        result = geometry.validate_mesh(self.cases['PM10'], mesh)
        self.assertEqual(result['mask_mismatches'], 0)
        self.assertIn('area_mismatch', result['errors'])
        self.assertIn('overlapping_interiors', result['errors'])

    def test_reversing_winding_keeps_domain(self):
        self.assertEqual(geometry.alpha_mask(self.cases['PM03']), geometry.alpha_mask(self.cases['PM09']))
        mesh = self.square(); mesh['triangles'] = [list(reversed(t)) for t in mesh['triangles']]
        self.assertTrue(geometry.validate_mesh(self.cases['PM01'], mesh)['valid'])

    def test_hull_and_constrained_domains_are_distinct(self):
        case = self.cases['PM03']
        self.assertEqual(geometry.domain_area(geometry.hull_case(case)), 2304)
        self.assertEqual(geometry.domain_area(case), 2048)

    def test_invalid_input_domains_are_rejected(self):
        variants = []
        bad = copy.deepcopy(self.cases['PM01']); bad['expected_area'] += 1; variants.append(bad)
        bad = copy.deepcopy(self.cases['PM01']); bad['components'][0]['rings'][0].append([8,8]); variants.append(bad)
        bad = copy.deepcopy(self.cases['PM01']); bad['components'][0]['rings'][0][0][0] = float('inf'); variants.append(bad)
        bad = copy.deepcopy(self.cases['PM03']); bad['components'][0]['rings'][1][0] = [1,1]; variants.append(bad)
        bad = copy.deepcopy(self.cases['PM10']); bad['components'][0]['interior'] = [[1,1]]; variants.append(bad)
        bad = copy.deepcopy(self.cases['PM01']); bad['components'][0]['rings'][0] = [[8,8],[56,56],[8,56],[56,8]]; variants.append(bad)
        for case in variants:
            with self.assertRaises(ValueError): geometry.validate_case(case)
        bad = copy.deepcopy(self.cases['PM01'])
        bad['components'][0]['rings'][0] = [[8,8],[56,56],[8,56],[48,8]]
        with self.assertRaisesRegex(ValueError, 'self-intersecting'):
            geometry.validate_case(bad)

    def test_fixture_is_uncompressed_and_deterministic(self):
        data = geometry.mask_tga(self.cases['PM03'])
        self.assertEqual(data, geometry.mask_tga(self.cases['PM09']))
        self.assertEqual(len(data), 18 + 64*64*4)
        self.assertEqual(data[18+3::4].count(255), 2048)


class ProtocolAndProvenance(unittest.TestCase):
    def test_valid_native_result(self):
        value = campaign.decode_mesh(b'P04_RESULT_V1 3 1 10 0 0 1 0 0 1 0 1 2')
        self.assertEqual(value['triangles'], [[0,1,2]])
        self.assertEqual(value['solver_ns'], 10)

    def test_bad_or_unbounded_protocol_is_rejected(self):
        base = b'P04_RESULT_V1 3 1 10 0 0 1 0 0 1 0 1 2'
        for data in [b'', base.replace(b'_V1',b'_V2'), base+b' 0', base[:-2],
                     base.replace(b'3 1 10',b'9999999 1 10'),base.replace(b'3 1 10',b'3 1 -1'),
                     base.replace(b'0 0 1 0',b'nan 0 1 0'),base[:-1]+b'3', b'x'*(campaign.MAX_IO+1)]:
            with self.assertRaises((ValueError, UnicodeError)):campaign.decode_mesh(data)

    def test_exact_original_methods_are_injected(self):
        source = (ROOT/'source/creator/viewport/common/mesh.d').read_text()
        for name in campaign.METHODS:
            body = campaign.extract_method(source,name)
            self.assertIn(body, source)
        with self.assertRaises(ValueError):campaign.extract_method(source,'doesNotExist')
        with self.assertRaises(ValueError):campaign.extract_method(source+'\n'+campaign.extract_method(source,'autoTriangulate'),'autoTriangulate')

    def test_research_cannot_approve_production(self):
        catalog=json.loads(campaign.CATALOG.read_text())
        campaign.catalog_check(catalog)
        for key in ['stage_complete','production_dependencies_approved']:
            invalid=copy.deepcopy(catalog);invalid[key]=True
            with self.assertRaises(ValueError):campaign.catalog_check(invalid)

    def test_source_change_invalidates_catalog(self):
        catalog=json.loads(campaign.CATALOG.read_text());catalog['original']['sha256']='0'*64
        with self.assertRaises(ValueError):campaign.catalog_check(catalog)

    def test_notice_line_endings_are_canonical_but_terms_are_not_ignored(self):
        with tempfile.TemporaryDirectory() as temporary:
            p=Path(temporary)/'LICENSE'
            p.write_bytes(b'Copyright A\nTerms apply.\n')
            expected=campaign.notice_sha(p,'lf')
            p.write_bytes(b'Copyright A\r\nTerms apply.\r\n')
            self.assertEqual(campaign.notice_sha(p,'lf'),expected)
            p.write_bytes(b'Copyright B\r\nTerms apply.\r\n')
            self.assertNotEqual(campaign.notice_sha(p,'lf'),expected)
            with self.assertRaises(ValueError):campaign.notice_sha(p,'ignore-content')

    def test_paths_cannot_escape_cache(self):
        for path in ['../outside','/etc/passwd']:
            with self.assertRaises(ValueError):campaign.safe_path(ROOT/'build/p04',path)

    def test_candidate_cache_requires_pinned_clean_files_and_notices(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache=Path(temporary);repo=cache/'CDT';repo.mkdir()
            def git(*args):
                return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout.strip()
            git('init','-q');git('config','core.autocrlf','false')
            (repo/'header.h').write_text('sample header\n');(repo/'LICENSE').write_text('sample notice\n')
            git('add','header.h','LICENSE')
            git('-c','user.name=P04 tests','-c','user.email=p04-tests@example.invalid','commit','-q','-m','fixture')
            candidate={'name':'CDT','commit':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),
                       'header_files':[{'file':'header.h','sha256':campaign.sha(repo/'header.h')}],
                       'license_files':[{'file':'LICENSE','sha256':campaign.sha(repo/'LICENSE')}]}
            self.assertEqual(campaign.ensure_candidate(candidate,cache,False),repo)
            (repo/'header.h').write_text('changed\n')
            with self.assertRaisesRegex(ValueError,'dirty'):campaign.ensure_candidate(candidate,cache,False)
            git('restore','header.h')
            candidate['license_files'][0]['sha256']='0'*64
            with self.assertRaisesRegex(ValueError,'hash differs'):campaign.ensure_candidate(candidate,cache,False)


if __name__ == '__main__':unittest.main()
