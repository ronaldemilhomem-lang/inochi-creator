from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p17"))
from external_readers import compare_layers, rounded_rgba


class ExternalReaderTests(unittest.TestCase):
    def test_rounding_and_maximum(self):
        self.assertEqual(rounded_rgba(bytes.fromhex("000000800081ffff")), bytes([0, 0, 1, 255]))

    def test_duplicate_renaming_keeps_other_differences(self):
        layer = dict(left=0, top=0, name="olho", width=1, height=1,
                     opacity=255, visible=True, rgba="ff0000ff")
        doc = dict(width=1, height=1, layers=[layer, layer])
        actual = dict(doc, layers=[layer, dict(layer, name="olho #1", left=1)])
        result = compare_layers(doc, actual)
        self.assertFalse(result["exact"])
        self.assertEqual(result["differences"], ["layer[1].left"])
        self.assertEqual(len(result["duplicate_renames"]), 1)
        single = dict(doc, layers=[layer])
        self.assertEqual(compare_layers(single, dict(single, layers=[dict(layer, name="olho #1")]))
                         ["differences"], ["layer[0].name"])


class GimpTreeTests(unittest.TestCase):
    def setUp(self):
        self.layer = dict(name="olho", width=2, height=1, top=1, left=-1,
                          visible=True, opacity=127, rgba="ff0000ff00ff00ff")
        self.group = dict(name="rosto", visible=False, opacity=255,
                          children=[self.layer, dict(self.layer, name="boca")])
        self.expected = dict(width=4, height=4, layers=[self.group])
        self.got = dict(self.group, children=list(reversed(self.group["children"])))

    def compare(self, group):
        from external_readers import compare_tree
        return compare_tree(self.expected, dict(self.expected, layers=[group]))

    def test_hidden_group_and_order(self):
        report = self.compare(self.got)
        self.assertTrue(report["exact"])
        self.assertEqual(report["hidden_groups"], 1)
        for bad in (self.group, dict(self.got, visible=True), dict(self.got, children=[]),
                    self.layer, dict(self.got, mask={})):
            with self.subTest(bad=bad):
                self.assertTrue(self.compare(bad)["differences"])

    def test_shifted_mask_clips_to_layer_and_preserves_background(self):
        from external_readers import expected_mask
        mask = dict(left=-2, top=1, width=2, height=1, defaultColor=255,
                    rgba="111111ff808080ff")
        layer = dict(self.layer, mask=mask)
        self.assertEqual(expected_mask(layer)["gray"], "80ff")
        self.assertEqual(expected_mask(dict(layer, mask=dict(mask, top=-4)))["gray"], "ffff")

    def test_mask_disabled_missing_or_corrupted(self):
        self.group["children"][0] = dict(self.layer, mask=dict(left=0, top=1, width=1,
                                          height=1, defaultColor=0, rgba="abababff"))
        mask = dict(width=2, height=1, enabled=True, gray="00ab")
        for value in (mask, None, dict(mask, enabled=False), dict(mask, gray="00ac")):
            actual = dict(self.got, children=[self.got["children"][0], dict(self.layer, mask=value)])
            self.assertEqual(self.compare(actual)["exact"], value == mask)


class GimpProjectionTests(unittest.TestCase):
    def setUp(self):
        self.expected = bytes.fromhex("204040ffa0c0ffffff6a6aff")
        self.actual = dict(width=3, height=1, projection=self.expected.hex(),
                           layers=[dict(mode=mode, blend_space="auto", composite_space="auto")
                                   for mode in ("hsv-hue", "screen", "multiply", "normal")])

    def test_swatches_follow_front_first_gimp_order(self):
        from external_readers import projection_metrics
        report = projection_metrics(self.expected, self.actual, swatches=True)
        self.assertTrue(report["passed"])
        self.assertEqual(report["swatches"]["multiply"]["mode"], "multiply")
        self.assertEqual(report["swatches"]["screen"]["observed"], [160, 192, 255, 255])
        self.assertEqual(report["swatches"]["hue"]["mode"], "hsv-hue")

    def test_hue_difference_is_not_hidden(self):
        from external_readers import projection_metrics
        self.actual["projection"] = self.expected[:8].hex() + "ff0000ff"
        report = projection_metrics(self.expected, self.actual, swatches=True)
        self.assertFalse(report["passed"])
        self.assertEqual(report["pixels_over_one_level"], 1)
        self.assertFalse(report["swatches"]["hue"]["exact"])
        self.assertTrue(report["swatches"]["screen"]["exact"])

    def test_bad_projection_fails(self):
        from external_readers import projection_metrics
        for bad in (dict(self.actual, layers=[]), dict(self.actual, width=1),
                    dict(self.actual, projection="00")):
            with self.assertRaises(ValueError):
                projection_metrics(self.expected, bad, swatches=True)

    def test_alpha_drift_is_measured_without_relaxing_strict_result(self):
        from external_readers import projection_metrics, render_summary
        report = projection_metrics(bytes([1, 2, 3, 127]), dict(projection="01020380"))
        self.assertEqual(report["alpha_max_delta"], 1)
        self.assertFalse(report["passed"])
        rows = [dict(gimp=dict(render=report))] * 14
        self.assertEqual(render_summary(rows), dict(checked=14, matched=0, passed=False))
        self.assertFalse(render_summary([])["passed"])

    def test_known_hue_does_not_excuse_other_changes(self):
        from external_readers import projection_metrics, within_render_baseline
        name = "verified/preview-blends.psd"
        self.actual["projection"] = self.expected[:8].hex() + "ff8553ff"
        self.actual["layers"][0]["mode"] = "lch-hue"
        report = projection_metrics(self.expected, self.actual, swatches=True)
        self.assertFalse(report["passed"])
        self.assertTrue(within_render_baseline(name, report))
        report["swatches"]["multiply"]["exact"] = False
        self.assertFalse(within_render_baseline(name, report))
        report["swatches"]["multiply"]["exact"] = True
        report["swatches"]["hue"]["observed"][1] += 1
        self.assertFalse(within_render_baseline(name, report))
