# SPDX-License-Identifier: BSD-2-Clause
import copy
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))
import p05_smoothing as smoothing
import p05_visual as visual
import p05_geometry as geometry


class SmoothingControls(unittest.TestCase):
    def case(self):
        # Known sliver at vertex 2: reflection across y=0 is exactly y=-0.1.
        return {"vertices":[[0,0],[2,0],[0,.1],[2,2],[0,2],[3,3]],
                "faces":[[0,1,2],[1,3,2],[3,4,2]],"handles":[0,1,3,4,5]}

    def test_positive_control_has_known_reflection_and_does_not_change_original(self):
        case=self.case();original=copy.deepcopy(case)
        before,proposal,origin=smoothing.controlled_repair(case)
        self.assertEqual([0,-.1],before[2]);self.assertEqual([0,.1],proposal[2])
        self.assertEqual(2,origin["vertex"]);self.assertAlmostEqual(.2,origin["displacement"])
        self.assertTrue(geometry.proposal_check(case,before,proposal)["accepted"])
        self.assertEqual(original,case)

    def test_control_with_no_free_vertex_is_refused(self):
        case=self.case();case["handles"]=list(range(6))
        with self.assertRaises(ValueError):smoothing.controlled_repair(case)

    def test_positive_control_cannot_relax_displacement_budget(self):
        case=self.case();case["vertices"]=[[x*10,y*10] for x,y in case["vertices"]]
        with self.assertRaises(ValueError):smoothing.controlled_repair(case)

    def test_anchor_change_remains_rejected_even_if_it_fixes_a_face(self):
        case=self.case();before,proposal,_=smoothing.controlled_repair(case)
        proposal[0][0]+=.01
        audit=geometry.proposal_check(case,before,proposal)
        self.assertIn("anchor_moved",audit["reasons"])
        self.assertFalse(smoothing.screen(audit,audit,{"aprovado":True})["accepted_in_lab"])

    def test_no_change_with_identical_pixels_does_not_become_a_repair(self):
        case=self.case();before,_,_=smoothing.controlled_repair(case)
        audit=geometry.proposal_check(case,before,before)
        self.assertIn("no_strict_reduction_of_bad_faces",audit["reasons"])
        self.assertFalse(smoothing.screen(audit,audit,{"aprovado":True})["accepted_in_lab"])

    def test_visual_budget_and_actual_sdk_geometry_are_required(self):
        yes={"accepted":True};no={"accepted":False}
        for geometry_,sdk,pixels in ((yes,yes,False),(yes,no,True),(no,yes,True)):
            self.assertFalse(smoothing.screen(geometry_,sdk,{"aprovado":pixels})["accepted_in_lab"])
        good=smoothing.screen(yes,yes,{"aprovado":True})
        self.assertTrue(good["accepted_in_lab"]);self.assertFalse(good["automatic_application"])
        self.assertEqual("original_after_preview_cancel",good["final_pose"])

    def test_interruption_cancels_an_otherwise_eligible_preview(self):
        result=smoothing.screen({"accepted":True},{"accepted":True},{"aprovado":True},cancelled=True)
        self.assertFalse(result["accepted_in_lab"])
        self.assertIn("controlled_preview_interrupted",result["reasons"])

    def test_blended_proposal_uses_known_endpoints_and_rejects_bad_strength(self):
        self.assertEqual([[1.,2.]],smoothing.blend([[0.,0.]],[[4.,8.]],.25))
        self.assertEqual([[4.,8.]],smoothing.blend([[0.,0.]],[[4.,8.]],1))
        for strength in (0,-1,1.01,True,float("nan")):
            with self.assertRaises(ValueError):smoothing.blend([[0,0]],[[1,1]],strength)
        with self.assertRaises(ValueError):smoothing.blend([[0,0]],[],1)

    def test_physical_backend_coordinates_and_invalid_values(self):
        frame={"unit":10,"center":[90,60]}
        self.assertEqual([[1.,2.]],smoothing.unphysical([[100,80]],frame))
        for points in ([[math.nan,0]],[[True,0]],[[1]],[[1,2,3]]):
            with self.assertRaises(ValueError):smoothing.unphysical(points,frame)

    def test_check_does_not_access_models_or_network(self):
        with patch.object(visual,"verified_models",side_effect=AssertionError("download")):
            self.assertEqual(0,smoothing.main(["check"]))

    def test_unexpected_skip_or_nonboolean_backend_success_cannot_pass(self):
        sdk={k:True for k in ("state_restored","rollback_pixels_identical","rollback_reload_pixels_identical",
                             "rollback_inp_equal","mesh_uv_origin_indices_uuid_preserved","texture_pixels_preserved")}
        sdk.update(preview_cancelled_by_control=False,preview_inp_exercised=True,final_state="original_pose_after_preview_cancel")
        self.assertTrue(smoothing.backend_invariants(sdk,"native_proposal"))
        for key,value in (("preview_inp_exercised",False),("preview_inp_exercised",1),("preview_cancelled_by_control",True),
                          ("state_restored",1),("final_state","preview_left_active")):
            self.assertFalse(smoothing.backend_invariants(dict(sdk,**{key:value}),"native_proposal"))
        interrupted=dict(sdk,preview_cancelled_by_control=True,preview_inp_exercised=False)
        self.assertTrue(smoothing.backend_invariants(interrupted,"interrupt_control"))
        self.assertFalse(smoothing.backend_invariants(interrupted,"positive_control"))


class SmoothingProvenance(unittest.TestCase):
    def report(self):
        names={"tools/p05_visual.py","pilotos/p05-deformacoes/visual_host.d","tools/a06_roundtrip.py","BASE.lock",*visual.SHARED_SOURCES}
        return {"result":"research_executed_with_findings","failures":[],"cases":[{"accepted":True}]*80,
                "source_sha256":{name:visual.sha(ROOT/name) for name in names}}

    def test_only_complete_visual_campaign_with_current_shared_sources_can_be_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"report.json";r=self.report();path.write_text(json.dumps(r))
            self.assertEqual(r,smoothing.verified_visual_report(path))
            for change in ("missing_common","tampered","one_failed_case","incomplete","extra_path"):
                invalid=copy.deepcopy(r)
                if change=="missing_common":invalid["source_sha256"].pop(visual.SHARED_SOURCES[0])
                elif change=="tampered":invalid["source_sha256"][visual.SHARED_SOURCES[0]]="0"*64
                elif change=="one_failed_case":invalid["cases"][0]["accepted"]=False
                elif change=="incomplete":invalid["failures"]=["stopped"]
                elif change=="extra_path":invalid["source_sha256"]["../private"]="0"*64
                path.write_text(json.dumps(invalid))
                with self.subTest(change=change),self.assertRaises(ValueError):smoothing.verified_visual_report(path)

    def test_missing_model_cache_never_downloads_without_explicit_flag(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(visual.models,"fetch_models",side_effect=AssertionError("download")):
            with self.assertRaises(ValueError):visual.verified_models(Path(directory),False)


if __name__=="__main__":unittest.main()
