# SPDX-License-Identifier: BSD-2-Clause
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import p05_weight_edits as edits
from p05_continuity import measure_sweep, POSE_SAMPLES


class WeightEditing(unittest.TestCase):
    def test_redistribution_preserves_proportions_and_lock(self):
        before = [.25, .25, .375, .125, 0]
        changed, reason = edits.edit_weight(before, 1, .5, (0,))
        self.assertIsNone(reason)
        self.assertEqual(changed, (.25, .5, .1875, .0625, 0))
        self.assertEqual(before, [.25, .25, .375, .125, 0])

    def test_full_row_refuses_implicit_replacement(self):
        result, reason = edits.edit_weight(edits.START, 4, .01, edits.LOCKED)
        self.assertEqual((edits.START, "influence_limit"), (result, reason))

    def test_infeasible_remainder_leaves_row_intact(self):
        cases = (
            ((.4, .6, 0), 1, .2, (0,), "no_unlocked_recipient"),
            ((.4, .6, 0), 1, .8, (0,), "locked_budget"),
            ((.4, .6, 0), 0, .8, (0,), "target_locked"),
            ((0, 0, 0), 2, 1, (), "unbound"),
        )
        for row, index, desired, locked, reason in cases:
            with self.subTest(reason=reason):
                self.assertEqual((row, reason), edits.edit_weight(row, index, desired, locked))

    def test_replacement_can_pass_through_zero_at_fixed_capacity(self):
        rows = edits.replacement_sweep()
        self.assertEqual(len(rows), 17)
        self.assertEqual(rows[0], edits.START)
        self.assertEqual(rows[8][3:], (0, 0))
        self.assertAlmostEqual(rows[-1][4], edits.START[3])
        for row in rows:
            self.assertEqual(row[:2], edits.START[:2])
            self.assertTrue(row[3] == 0 or row[4] == 0)
            self.assertAlmostEqual(math.fsum(row), 1)

    def test_bad_rows_and_invalid_input_refused(self):
        for row in ((-.1, 1.1), (float("nan"), 1), (.4, .1), (.2,)*5, (True, 0)):
            with self.subTest(row=row), self.assertRaises(ValueError):
                edits.edit_weight(row, 0, .5)
        for target, value, locked in ((True, .5, ()), (0, float("inf"), ()), (0, .5, (1, 1)), (0, .5, (6,))):
            with self.subTest(target=target, value=value, locked=locked), self.assertRaises(ValueError):
                edits.edit_weight((.5, .5), target, value, locked)


class PoseSweep(unittest.TestCase):
    def test_detects_lost_or_different_return_frame(self):
        case = {"vertices": [[0, 0], [2, 0], [0, 2]], "faces": [[0, 1, 2]],
                "transforms": [[1, 0, 1, 0, 1, 0]]}
        frame = {"center": [0, 0], "unit": 1}
        weights = [[1], [1], [1]]
        positions = [[[alpha, 0], [2 + alpha, 0], [alpha, 2]] for alpha in POSE_SAMPLES]
        self.assertAlmostEqual(measure_sweep(positions, case, frame, weights)["max_step"], 1 / 32)
        with self.assertRaises(ValueError):
            measure_sweep(positions[:-1], case, frame, weights)
        positions[-1][0][0] = 1e-6
        with self.assertRaises(ValueError):
            measure_sweep(positions, case, frame, weights)


if __name__ == "__main__":
    unittest.main()
