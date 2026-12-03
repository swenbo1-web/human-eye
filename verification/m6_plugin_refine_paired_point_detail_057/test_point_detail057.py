"""Check exact classification boundaries in the compact point representation."""

import json
import unittest

import numpy as np

from human_eye_plugin.local_refine_bilateral_change import _point_detail


class PointDetailTests(unittest.TestCase):
    def test_round_trip_keeps_zero_unknowns_and_threshold_neighbours_distinct(self):
        threshold = 0.008
        nearer = np.nextafter(threshold, np.inf)
        farther = np.nextafter(-threshold, -np.inf)
        values = np.array([[0.0, threshold, nearer, -threshold, farther, 0.0, 0.0, 0.0]])
        visible = np.array([[True, True, True, True, True, False, True, True]])
        point = np.array([[True, True, True, True, True, False, False, True]])
        valid = np.array([[True, True, True, True, True, False, False, False]])
        detail = _point_detail(np.arange(8) * 0.25, np.array([0.0]), values, visible, point, valid)
        decoded = json.loads(json.dumps(detail, allow_nan=False))
        cells = decoded["rows"][0]
        self.assertEqual(cells, [0.0, threshold, nearer, -threshold, farther, "V", "R", "E"])
        self.assertEqual(decoded["toward_temple_mm"], [0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75])
        self.assertEqual(decoded["up_mm"], [0.0])
        self.assertEqual(decoded["numeric_resolution_mm"], threshold)
        self.assertEqual(set(decoded["unknown_codes"]), {"V", "R", "E"})

    def test_nonfinite_measured_value_does_not_become_a_usable_cell(self):
        axes = np.array([0.0])
        sample = np.array([[np.nan]])
        visible = np.array([[True]])
        with self.assertRaisesRegex(ValueError, "opposite_eye_point_change_not_finite"):
            _point_detail(axes, axes, sample, visible, visible, visible)


if __name__ == "__main__":
    unittest.main()
