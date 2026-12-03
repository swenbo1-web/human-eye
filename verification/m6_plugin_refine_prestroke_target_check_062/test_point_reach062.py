"""Boundary regressions for the production read-only displacement certificate."""

from pathlib import Path
import sys
from unittest import TestCase, main


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from human_eye_plugin.local_refine_prestroke import point_reach


def point(coefficients, writable, interval):
    return {"barycentric": list(coefficients), "vertices": [11, 22, 33],
            "write_support": {"writable_vertices": list(writable)}, "interval_mm": list(interval)}


class OriginalAllowance(TestCase):
    def test_yanyite_one_positive_corner_three_distinct_intervals(self):
        totals = .5305189497019154
        controls = (
            (.12429253080899696, (.3208741762123604, .43343305925931436), True),
            (.3017172943221899, (.264296537676311, .37685542072326494), False),
            (.04092605652113166, (.22530966392520077, .33786854697215474), True),
        )
        for coefficient, interval, arrival_impossible in controls:
            with self.subTest(coefficient=coefficient):
                row = point((.18, .82-coefficient, coefficient), [33], interval)
                proof = point_reach(row, 1.02, totals, .002)
                upper = coefficient * totals
                self.assertAlmostEqual(proof["optimistic_raw_upper_mm"], upper, places=13)
                self.assertGreaterEqual(proof["conservative_upper_mm"], upper+.002-1.e-14)
                self.assertEqual(proof["nominal_interval"], "ruled_out")
                self.assertEqual(proof["any_target_within_tolerance"],
                                 "ruled_out" if arrival_impossible else "not_ruled_out")
                self.assertEqual(proof["whole_interval_within_tolerance"], "ruled_out")

    def test_all_three_corners_fixed(self):
        proof = point_reach(point((.25, .25, .50), [], (.2,.3)), 1., 2., .002)
        self.assertEqual(proof["optimistic_raw_upper_mm"], 0.)
        self.assertLessEqual(proof["conservative_upper_mm"], .002000000000001)
        self.assertEqual(proof["any_target_within_tolerance"], "ruled_out")

    def test_greedy_uses_current_total_single_time(self):
        proof = point_reach(point((.5, .3, .2), [11,22,33], (.7,.75)), 1., 1.5, 0.)
        self.assertAlmostEqual(proof["optimistic_raw_upper_mm"], .65, places=14)
        self.assertEqual(proof["nominal_interval"], "ruled_out")
        self.assertEqual(proof["any_target_within_tolerance"], "not_ruled_out")
        self.assertEqual(proof["whole_interval_within_tolerance"], "not_ruled_out")
        fixed = point_reach(point((.5, .3, .2), [22,33], (.7,.8)), 1., 1.5, 0.)
        self.assertAlmostEqual(fixed["optimistic_raw_upper_mm"], .4, places=14)

    def test_closed_equal_endpoints_are_not_ruled_out(self):
        base = (.5, .25, .25)
        nominal = point_reach(point(base, [11], (.25,.30)), .5, .5, 0.)
        arrival = point_reach(point(base, [11], (.25+.105,.50)), .5, .5, 0.)
        whole = point_reach(point(base, [11], (.30,.25+.105)), .5, .5, 0.)
        self.assertEqual(nominal["nominal_interval"], "not_ruled_out")
        self.assertEqual(arrival["any_target_within_tolerance"], "not_ruled_out")
        self.assertEqual(whole["whole_interval_within_tolerance"], "not_ruled_out")
        above = point_reach(point(base, [11], (.25+.105+1.e-7,.50)), .5, .5, 0.)
        self.assertEqual(above["any_target_within_tolerance"], "ruled_out")

    def test_one_placement_cannot_cover_an_overwide_target_interval(self):
        proof = point_reach(point((.5, .25, .25), [11,22,33], (.2,.42)), 1., 2., 0.)
        self.assertEqual(proof["nominal_interval"], "not_ruled_out")
        self.assertEqual(proof["any_target_within_tolerance"], "not_ruled_out")
        self.assertEqual(proof["whole_interval_within_tolerance"], "ruled_out")


if __name__ == "__main__":
    main()
