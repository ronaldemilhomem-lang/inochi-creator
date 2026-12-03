# SPDX-License-Identifier: BSD-2-Clause
import copy
import math
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))
import p05_geometry as g
import p05_deformations as p


class WeightPolicies(unittest.TestCase):
    def setUp(self):self.cases=p.load_cases()

    def test_local_idw_removes_cross_island_weights(self):
        c=self.cases[7];before=g.inverse_distance(c);after=g.inverse_distance(c,components_only=True)
        self.assertGreater(max(sum(row[2:]) for row in before[:9]),.3)
        self.assertTrue(all(row[2:]==[0,0] for row in after[:9]))
        self.assertTrue(all(row[:2]==[0,0] for row in after[9:]))
        self.assertTrue(g.weights_check(after,18,4)["valid"])

    def test_local_idw_preserves_each_anchor(self):
        for c in self.cases:
            if p.expected_rejection(c,"libigl-idw4-component"):continue
            weights=g.inverse_distance(c,components_only=True)
            for i,b in enumerate(c["handles"]):self.assertEqual([int(j==i) for j in range(len(c["handles"]))],weights[b])

    def test_projection_caps_five_and_breaks_ties_by_handle_index(self):
        c=self.cases[9];raw=[[.2]*5 for _ in c["vertices"]]
        projected,audit=g.project_four(c,raw)
        self.assertTrue(all(row==[.25,.25,.25,.25,0] for row in projected))
        self.assertEqual(.2,audit["maximum_removed_positive_mass"])
        self.assertEqual(0,audit["negative_roundoff_values_clipped"])
        self.assertTrue(g.weights_check(projected,25,5)["within_four_influences"])
        self.assertTrue(all(row==[.2]*5 for row in raw))

    def test_projection_filters_by_component_before_normalizing(self):
        c=self.cases[7];projected,audit=g.project_four(c,[[.25]*4]*18)
        self.assertTrue(all(row==[.5,.5,0,0] for row in projected[:9]))
        self.assertTrue(all(row==[0,0,.5,.5] for row in projected[9:]))
        self.assertEqual(.5,audit["maximum_removed_positive_mass"])

    def test_projection_rejects_material_negative_nonfinite_and_empty_rows(self):
        c=self.cases[0]
        for value in (-.01,math.nan,math.inf,0):
            raw=copy.deepcopy(c["manual_weights"]);raw[4]=[value,0]
            with self.assertRaises(ValueError):g.project_four(c,raw)

    def test_negative_roundoff_is_audited_without_altering_raw_matrix(self):
        c=self.cases[0];raw=[[-1e-10,1+1e-10] for _ in range(9)];saved=copy.deepcopy(raw)
        projected,audit=g.project_four(c,raw)
        self.assertEqual([[0,1]]*9,projected)
        self.assertEqual(9,audit["negative_roundoff_values_clipped"])
        self.assertEqual(saved,raw)

    def test_foreign_weights_cannot_supply_missing_local_influence(self):
        c=self.cases[7];raw=[[0,0,1,0]]*9+[[1,0,0,0]]*9
        with self.assertRaisesRegex(ValueError,"vertex_without_influence"):g.project_four(c,raw)

    def test_unanchored_component_is_explicit_for_both_policies(self):
        c=self.cases[8]
        with self.assertRaisesRegex(ValueError,"component_without_anchor"):g.inverse_distance(c,components_only=True)
        with self.assertRaisesRegex(ValueError,"component_without_anchor"):g.project_four(c,c["manual_weights"])
        for v in g.POLICY_VARIANTS:self.assertTrue(p.expected_rejection(c,v))

    def test_isolated_last_vertex_is_a_component_without_anchor(self):
        c=copy.deepcopy(self.cases[0]);c["vertices"].append([99,99]);c["manual_weights"].append([1,0])
        g.validate_case(c)
        for variant in ("libigl-harmonic",)+g.POLICY_VARIANTS:self.assertTrue(p.expected_rejection(c,variant))
        with self.assertRaisesRegex(ValueError,"component_without_anchor"):g.inverse_distance(c,components_only=True)

    def test_sdk_input_uses_native_pose_without_blending_twice(self):
        c=self.cases[3]
        result={"weights":c["manual_weights"],"vertices":[[x+.375,y-.125] for x,y in c["vertices"]]}
        tokens=g.encode_sdk_pose(c,result).decode().split()
        self.assertEqual(1,float(tokens[4]))
        self.assertEqual([.375,-.125]*len(c["vertices"]),list(map(float,tokens[-2*len(c["vertices"]):])))
        self.assertEqual(.5,c["alpha"])

    def test_policy_evaluation_requires_unrestricted_baseline(self):
        c=self.cases[0];r={"weights":c["manual_weights"],"vertices":c["vertices"],"proposal":[]}
        for variant in g.POLICY_VARIANTS:
            with self.assertRaisesRegex(ValueError,"baseline required"):p.evaluate(c,variant,r)

    def test_policy_comparator_catches_old_island_leak(self):
        c=self.cases[7];weights=g.inverse_distance(c)
        r={"weights":weights,"vertices":g.reference_pose(c,weights),"proposal":[]}
        self.assertFalse(p.evaluate(c,"libigl-idw4-component",r,r)["contract_valid"])

    def test_projected_matrix_is_not_misrepresented_as_harmonic_solution(self):
        c=self.cases[9];raw=[[.2]*5 for _ in c["vertices"]]
        for i,b in enumerate(c["handles"]):raw[b]=[float(i==j) for j in range(5)]
        weights,_=g.project_four(c,raw)
        baseline={"weights":raw,"vertices":g.reference_pose(c,raw),"proposal":[]}
        result={"weights":weights,"vertices":g.reference_pose(c,weights),"proposal":[]}
        audit=p.evaluate(c,"libigl-harmonic4-component",result,baseline)
        self.assertTrue(audit["contract_valid"])
        self.assertGreater(audit["policy_audit"]["projected_cotangent_laplace_residual"],0)
        self.assertGreater(audit["policy_audit"]["maximum_pose_coordinate_delta"],0)
        self.assertFalse(audit["policy_audit"]["automatic_application_approved"])

    def test_normalization_does_not_approve_reflected_geometry(self):
        c=self.cases[5];weights=g.inverse_distance(c,components_only=True)
        result={"weights":weights,"vertices":g.reference_pose(c,weights),"proposal":[]}
        audit=p.evaluate(c,"libigl-idw4-component",result,result)
        self.assertTrue(audit["contract_valid"])
        self.assertEqual(8,audit["geometry"]["inverted_faces"])
        self.assertTrue(audit["has_quality_findings"])


if __name__=="__main__":unittest.main()
