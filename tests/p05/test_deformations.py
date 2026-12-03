# SPDX-License-Identifier: BSD-2-Clause
import copy
import json
import math
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))
import p05_geometry as g
import p05_deformations as p


class GeometryControls(unittest.TestCase):
    def setUp(self):
        self.cases=p.load_cases(); self.c=copy.deepcopy(self.cases[0])

    def test_eleven_owned_valid_cases(self):
        self.assertEqual(11,len(self.cases))
        for c in self.cases: g.validate_case(c)

    def test_identity(self):
        self.assertEqual(self.c["vertices"],g.reference_pose(self.c,self.c["manual_weights"]))

    def test_translation_independent_known_vertex(self):
        c=self.cases[1]; v=g.reference_pose(c,g.inverse_distance(c))
        self.assertEqual([1.25,.5],v[4])

    def test_rotation_transpose_detected(self):
        c=self.cases[2]; expected=[[-y,x] for x,y in c["vertices"]]
        self.assertEqual(expected,g.reference_pose(c,c["manual_weights"]))
        self.assertGreater(g.max_error(expected,[[y,-x] for x,y in c["vertices"]]),1)

    def test_half_pose(self):
        c=self.cases[3]
        self.assertEqual([1.25,-.25],g.reference_pose(c,c["manual_weights"])[1])

    def test_reflection_is_not_valid_rest_geometry(self):
        c=self.cases[5]; result=g.geometry(c,g.reference_pose(c,c["manual_weights"]))
        self.assertEqual(8,result["inverted_faces"])
        self.assertEqual(1,result["unsigned_area_ratio"])

    def test_collapse(self):
        c=self.cases[4]; result=g.geometry(c,g.reference_pose(c,c["manual_weights"]))
        self.assertEqual(8,result["collapsed_faces"])
        self.assertEqual(0,result["unsigned_area_ratio"])

    def test_fold_detected(self):
        c=self.cases[6]
        self.assertGreater(g.geometry(c,g.reference_pose(c,c["manual_weights"]))["inverted_faces"],0)

    def test_idw_nonnegative_unit_sum(self):
        for c in self.cases:
            report=g.weights_check(g.inverse_distance(c),len(c["vertices"]),len(c["handles"]))
            self.assertTrue(report["valid"]); self.assertTrue(report["within_four_influences"])

    def test_idw_handle_exact(self):
        c=self.cases[9]; w=g.inverse_distance(c)
        for j,i in enumerate(c["handles"]):
            self.assertEqual([int(k==j) for k in range(5)],w[i])

    def test_weights_reject_zero_negative_nan(self):
        for value in (0,-1,math.nan):
            w=copy.deepcopy(self.c["manual_weights"]); w[4]=[value,0]
            if math.isnan(value):
                with self.assertRaises(ValueError): g.weights_check(w,9,2)
            else: self.assertFalse(g.weights_check(w,9,2)["valid"])

    def test_five_influences_are_reported(self):
        report=g.weights_check([[.2]*5]*3,3,5)
        self.assertTrue(report["valid"]);self.assertFalse(report["within_four_influences"])

    def test_unanchored_island_requires_rejection(self):
        self.assertTrue(p.expected_rejection(self.cases[8],"libigl-harmonic"))
        self.assertFalse(p.expected_rejection(self.cases[7],"libigl-harmonic"))
        self.assertFalse(p.expected_rejection(self.cases[8],"sdk-offsets"))

    def test_harmonic_residual_detects_nonharmonic_weights(self):
        self.assertLess(g.harmonic_residual(self.c,[[1,0]]*9),1e-12)
        w=[[1,0] for _ in range(9)];w[4]=[0,1]
        self.assertGreater(g.harmonic_residual(self.c,w),.1)

    def test_comparator_rejects_wrong_pose_even_with_valid_weights(self):
        c=self.cases[1]
        r={"weights":c["manual_weights"],"vertices":c["vertices"],"proposal":[]}
        self.assertFalse(p.evaluate(c,"libigl-manual",r)["contract_valid"])

    def test_comparator_rejects_wrong_harmonic_boundary(self):
        r={"weights":[[1,0]]*9,"vertices":self.c["vertices"],"proposal":[]}
        self.assertFalse(p.evaluate(self.c,"libigl-harmonic",r)["contract_valid"])

    def test_comparator_rejects_wrong_idw_weights_even_when_pose_matches(self):
        c=self.cases[1];w=[[.5,.5]]*9
        r={"weights":w,"vertices":g.reference_pose(c,w),"proposal":[]}
        self.assertFalse(p.evaluate(c,"libigl-idw4",r)["contract_valid"])

    def test_proposal_keeps_good_mesh_and_rejects_anchor_drift(self):
        v=self.c["vertices"]
        self.assertFalse(g.proposal_check(self.c,v,v)["accepted"])
        bad=copy.deepcopy(v);bad[0][0]+=.1
        self.assertIn("anchor_moved",g.proposal_check(self.c,v,bad)["reasons"])

    def test_proposal_rejects_large_visually_unqualified_change(self):
        c=self.cases[6];posed=g.reference_pose(c,c["manual_weights"])
        report=g.proposal_check(c,posed,c["vertices"])
        self.assertFalse(report["accepted"])
        self.assertIn("displacement_budget_exceeded",report["reasons"])
        self.assertTrue(report["rollback_keeps_original"])

    def test_proposal_accepts_bounded_repair_with_anchors(self):
        c=copy.deepcopy(self.c);c["handles"]=[0,2]
        posed=copy.deepcopy(c["vertices"]);posed[4][1]=2.1
        repaired=copy.deepcopy(posed);repaired[4][1]=1.9
        self.assertTrue(g.proposal_check(c,posed,repaired)["accepted"])

    def test_bad_case_ids_vertices_faces_weights(self):
        for change in (lambda c:c["faces"][0].__setitem__(0,999),lambda c:c["vertices"][0].__setitem__(0,True),lambda c:c["handles"].__setitem__(0,2),lambda c:c["manual_weights"][0].__setitem__(0,0)):
            c=copy.deepcopy(self.c);change(c)
            with self.assertRaises(ValueError):g.validate_case(c)

    def test_rest_degenerate_or_duplicate_face_rejected(self):
        for face in ([0,1,2],self.c["faces"][0]):
            c=copy.deepcopy(self.c);c["faces"].append(face)
            with self.assertRaises(ValueError):g.validate_case(c)


class ProtocolControls(unittest.TestCase):
    def good(self): return b'P05_RESULT_V1 3 1 0 1 2 0 3 1 1 1 0 0 1 0 0 1'
    def test_valid_protocol(self):self.assertEqual(3,len(g.decode_result(self.good())["vertices"]))
    def test_invalid_version(self):
        with self.assertRaises(ValueError):g.decode_result(self.good().replace(b'V1',b'V2'))
    def test_truncated_trailing(self):
        for data in (self.good()[:-2],self.good()+b' 1'):
            with self.assertRaises(ValueError):g.decode_result(data)
    def test_negative_oversized_count_or_time(self):
        for data in (self.good().replace(b' 3 1',b' -3 1',1),self.good().replace(b' 3 1',b' 9999 1',1),self.good().replace(b' 0 1 2',b' 0 -1 2',1)):
            with self.assertRaises(ValueError):g.decode_result(data)
    def test_nan_and_byte_limit(self):
        for data in (self.good().replace(b' 1 1 1',b' nan 1 1'),b' '* (g.MAX_IO+1)):
            with self.assertRaises(ValueError):g.decode_result(data)
    def test_catalog_cannot_approve(self):
        cat=json.loads(p.CATALOG.read_text())
        for key in ('stage_complete','selection_made','production_dependencies_approved'):
            bad=copy.deepcopy(cat);bad[key]=True
            with self.assertRaises(ValueError):p.check_catalog(bad)
    def test_catalog_rejects_source_path_and_unfixed_revision(self):
        cat=json.loads(p.CATALOG.read_text())
        for key,value in (('repository','https://example.com/libigl'),('commit','main'),('source_root','../outside')):
            bad=copy.deepcopy(cat);bad['candidates'][0][key]=value
            with self.assertRaises(ValueError):p.check_catalog(bad)
    def test_existing_dependency_gate_preserved(self):
        status=p.gate();self.assertIn('A06',status['predecessors']);self.assertIn('P01',status['predecessors'])
        self.assertIn(status['stage_status'],('pendente','em_andamento'))


if __name__=='__main__':unittest.main()
