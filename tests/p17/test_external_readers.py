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
