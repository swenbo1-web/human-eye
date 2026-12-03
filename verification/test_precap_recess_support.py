"""Guards for the one-slot, proposal-only recess prescreen."""
import unittest

import numpy as np

from human_eye_plugin import contour_rank as rank


class TestPrecapRecessSupport(unittest.TestCase):
    def setUp(self):
        self.view = rank.View(0, (0., 0., 0.), 1., .01, 32, 304)
        self.depth = np.full((304, 32), .6)
        self.alignment = np.ones_like(self.depth)
        at = np.asarray([(40, 5), (40, 6), (40, 7), (41, 8), (41, 9), (42, 10)], dtype=float)
        at[:, 1] += .375
        self.points = rank._grid_points(self.view, at, np.full(len(at), .6))

    def test_subpixel_reprojection_requires_depth_and_discontinuity_guards(self):
        replay = rank._reprojected_first_depth
        self.assertEqual(len(replay(self.view, self.points, self.depth, self.alignment)), 6)
        # Identical projection but farther back than another thin visible layer.
        self.assertEqual(replay(self.view, self.points, self.depth - .0001, self.alignment), [])
        # An unrestricted interpolator hits the test point across this jump.
        row = self.depth.copy()
        row[40, 5], row[40, 6] = .3, 1.1
        self.assertAlmostEqual(row[40, 5] + .375 * (row[40, 6] - row[40, 5]), .6)
        self.assertEqual(replay(self.view, self.points[:1], row, self.alignment), [])
        self.assertEqual(replay(self.view, self.points, self.depth, self.alignment * .3), [])

    def test_only_one_genuine_ordinary_slot_can_be_exchanged(self):
        cap = rank.MAX_VERIFICATION_TRIALS
        rows = [{"yaw": 0, "kind": rank._KINDS[1], "row": row, "column": 10,
                 "score": float(cap - row), "grid_samples": [[row, 10]]}
                for row in range(cap + 1)]
        rows[-1][rank._PRECAP_TRIAL] = True
        result = rank.select(rows, {0: self.view}, 2.88, lambda *_: None)
        by_row = {item[2]:item[5] for item in result["_local_peak_order"]}
        self.assertEqual(result["work"]["regions_examined"], cap)
        self.assertEqual(by_row[cap], cap)
        self.assertIsNone(by_row[cap - 1])
        invalid = [*rows, {**rows[-1], "row": cap + 1}]
        with self.assertRaisesRegex(ValueError, "contour_pre_cap_recess_schedule_invalid"):
            rank.select(invalid, {0: self.view}, 2.88, lambda *_: None)
        with self.assertRaisesRegex(ValueError, "contour_pre_cap_recess_schedule_invalid"):
            rank.select([rows[-1]], {0: self.view}, 2.88, lambda *_: None)


if __name__ == "__main__":
    unittest.main()
