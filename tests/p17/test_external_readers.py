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
