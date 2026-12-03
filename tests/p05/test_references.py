# SPDX-License-Identifier: BSD-2-Clause
import copy
import json
import math
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))
import p05_references as ref
import p05_deformations as core


class ReferenceOracles(unittest.TestCase):
    def test_seventeen_hand_cases(self):self.assertEqual(17,len(ref.load_operations()))

    def test_expected_answers_never_enter_request(self):
        for c in ref.load_operations():
            req=json.loads(ref.request(c,7))
            self.assertFalse(any(k.startswith('expected') for k in req))
            self.assertNotIn('id',req)

    def test_point_bone_anchor_has_analytic_81_over_82(self):
        c=core.load_cases()[0];weights=ref.rigby_point_reference(c,1)
        self.assertAlmostEqual(81/82,weights[0][0],places=14)
        self.assertAlmostEqual(1/82,weights[0][1],places=14)
        self.assertEqual([.5,.5],weights[1])

    def test_distance_units_change_weights(self):
        c=core.load_cases()[0]
        a=ref.rigby_point_reference(c,1);b=ref.rigby_point_reference(c,64)
        self.assertLess(a[0][0],1);self.assertEqual(b[0],[1,0])

    def test_thresholds_have_different_boundaries(self):
        self.assertEqual([0,1],ref.normalize_reference([.0005,.9995],rigby=True))
        self.assertEqual([.0005,.9995],ref.normalize_reference([.0005,.9995],rigby=False))
        self.assertEqual([0,1],ref.normalize_reference([.001,.999],rigby=True))
        self.assertEqual([.0001,.9999],ref.normalize_reference([.0001,.9999],rigby=False))

    def test_cap_and_no_cap_are_not_conflated(self):
        self.assertEqual([.25,.25,.25,.25,0],ref.normalize_reference([.2]*5,rigby=True))
        self.assertEqual([.2]*5,ref.normalize_reference([.2]*5,rigby=False))

    def result(self,case):
        return {'weights':case['expected_weights'],'orders':case['expected_orders'],
                'return_values':case.get('expected_returns',[]),'changed_indices':case.get('expected_changed')}

    def test_source_match_does_not_approve_lock_change(self):
        c=ref.load_operations()[10];audit=ref.audit_operation(c,self.result(c))
        self.assertTrue(audit['source_behavior_matches'])
        self.assertFalse(audit['locked_weights_preserved'])
        self.assertAlmostEqual(.6,audit['maximum_locked_weight_change'])
        self.assertTrue(audit['quality_findings']);self.assertFalse(audit['adoption_approved'])

    def test_source_match_does_not_approve_five_influences(self):
        c=ref.load_operations()[1];a=ref.audit_operation(c,self.result(c))
        self.assertTrue(a['source_behavior_matches']);self.assertTrue(a['quality_findings'])
        self.assertEqual(5,a['weight_checks']['max_influences'])

    def test_empty_output_is_characterized_without_being_normalized(self):
        c=ref.load_operations()[6];a=ref.audit_operation(c,self.result(c))
        self.assertTrue(a['source_behavior_matches']);self.assertFalse(a['weight_checks']['valid'])
        self.assertTrue(a['quality_findings'])

    def test_restore_compares_locks_to_original_not_edited_table(self):
        for c in ref.load_operations()[12:14]:
            a=ref.audit_operation(c,self.result(c));self.assertTrue(a['locked_weights_preserved'])

    def test_paint_return_and_order_mismatches_fail(self):
        c=ref.load_operations()[14]
        for bad in ({**self.result(c),'orders':[[1,0],[0,1]]},{**self.result(c),'changed_indices':[]}):
            self.assertFalse(ref.audit_operation(c,bad)['source_behavior_matches'])

    def test_tampered_expected_pose_fails(self):
        c=ref.load_operations()[8];r=copy.deepcopy(self.result(c));r['weights'][0][0]+=.01
        self.assertFalse(ref.audit_operation(c,r)['source_behavior_matches'])


class ReferenceProtocol(unittest.TestCase):
    def good(self):
        return {'protocol':'P05_REFS_RESULT_V1','node':'v24.22.3','unique_outputs':1,'warmup_calls_discarded':1,
                'weights':[[.5,.5]],'orders':[[0,1]],'return_values':[],'changed_indices':None,'algorithm_ns_samples':[1,2]}
    def parse(self,r):return ref.decode(json.dumps(r).encode(),1,2,2)
    def test_valid(self):self.assertEqual([[.5,.5]],self.parse(self.good())['weights'])
    def test_version_nondeterminism_and_bool_counters_rejected(self):
        for key,val in [('protocol','P05_REFS_RESULT_V2'),('unique_outputs',2),('unique_outputs',True),('warmup_calls_discarded',True),('node','v22.0.0')]:
            with self.assertRaises(ValueError):self.parse({**self.good(),key:val})
    def test_nonfinite_bool_and_missing_weights_rejected(self):
        for weights in ([[math.nan,0]],[[True,0]],[[.5]]):
            with self.assertRaises(ValueError):self.parse({**self.good(),'weights':weights})
    def test_wrong_order_does_not_hide_influence(self):
        for order in ([[0]],[[0,0]],[[0,2]],[[0,True]]):
            with self.assertRaises(ValueError):self.parse({**self.good(),'orders':order})
    def test_timing_samples_and_limit(self):
        for t in ([1],[-1,2],[True,2],[1.5,2]):
            with self.assertRaises(ValueError):self.parse({**self.good(),'algorithm_ns_samples':t})
        with self.assertRaises(ValueError):ref.decode(b' '*(1048576+1),1,2,2)
    def test_catalog_cannot_approve_or_change_revisions(self):
        c=json.loads(ref.CATALOG.read_text())
        for k in ('stage_complete','selection_made','production_dependencies_approved'):
            with self.assertRaises(ValueError):ref.catalog_check({**c,k:True})
        c['references'][0]['commit']='main'
        with self.assertRaises(ValueError):ref.catalog_check(c)
    def test_return_values_have_explicit_types(self):
        for returns in ([1],['true'],[True,False]):
            with self.assertRaises(ValueError):self.parse({**self.good(),'return_values':returns})
    def test_changed_vertex_indices_are_bounded_unique_integers(self):
        for changed in ([1],[-1],[0,0],[False]):
            with self.assertRaises(ValueError):self.parse({**self.good(),'changed_indices':changed})


if __name__=='__main__':unittest.main()
