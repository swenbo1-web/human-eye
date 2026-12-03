"""Analytical controls for a piecewise-linear, registered nasal half section."""
from collections import defaultdict
from fractions import Fraction
import unittest
from unittest.mock import patch

import numpy as np

from human_eye_plugin import local_refine_opposite_eye as eye
from human_eye_plugin.local_refine_profile import _Span


def profile(*heights):
    return [(Fraction(i - len(heights) + 1), Fraction(str(height))) for i, height in enumerate(heights)]


class TestClosedHalf(unittest.TestCase):
    def setUp(self):
        self.resolution = Fraction(".008")

    def maximum(self, *heights):
        return eye._nasal_maximum(profile(*heights), self.resolution)

    def test_center_can_exceed_every_strict_nasal_knot(self):
        self.assertEqual(self.maximum(0, .14, .22, .25), (0, Fraction(".25"), "center_boundary", 0, ()))

    def test_nasal_endpoint_can_be_the_highest(self):
        self.assertEqual(self.maximum(0, -.10, -.02), (-2, 0, "nasal_boundary", -2, ()))

    def test_equal_height_range_reaches_center(self):
        self.assertEqual(self.maximum(0, .12, .25, .25), (0, Fraction(".25"), "multiple", -1, ()))

    def test_entire_half_flat(self):
        self.assertEqual(self.maximum(0, 0, 0), (0, 0, "multiple", -2, ()))

    def test_disjoint_ties_are_not_reported_as_a_plateau(self):
        self.assertEqual(self.maximum(0, .25, .12, .25, .1), (-1, Fraction(".25"), "multiple", -1, ()))

    def test_two_flanks_use_the_first_resolvable_drop(self):
        offset, height, location, _, flanks = self.maximum(0, .192, .207, .201, .189)
        self.assertEqual((offset, height, location), (-2, Fraction(".207"), "interior"))
        self.assertEqual(flanks, ((-3, Fraction(".192")), (0, Fraction(".189"))))

    def test_resolution_equality_does_not_establish_a_flank(self):
        offset, _, location, _, flanks = self.maximum(0, .25, .242)
        self.assertEqual((offset, location), (-1, "interior"))
        self.assertEqual(flanks, ((-2, 0), None))


class TestWitnessAvailability(unittest.TestCase):
    def read(self, *, obstruct_at=None, substitute_at=None, center_level=".1"):
        xy = [(-2, 0), (-1, Fraction(".25")), (0, Fraction(center_level)), (2, 0)]
        intervals = []
        for (left, a), (right, b) in zip(xy, xy[1:]):
            slope = Fraction(b - a, right - left)
            intervals.append((Fraction(left), Fraction(right),
                              _Span(Fraction(left), Fraction(right), a - slope * left, slope,
                                    None, 0, (0, 1, 2), (), True)))

        def probes(points, *_args, **_kwargs):
            return [(None, "angle_foreign_first_layer") if x == obstruct_at else
                    ((int(x == substitute_at), (.2, .3, .5), (x, 0., 0.)), None) for x, *_ in points]

        known = {Fraction(-2): probes([(-2, 0., 0.)])[0]}
        budget = eye._Budget(eye.perf_counter_ns() + 1_000_000_000)
        with patch.object(eye, "_confirmed", side_effect=probes):
            maximum, crest = eye._nasal_evidence(
                intervals, Fraction(2), Fraction(1), np.zeros(3), np.array([1., 0., 0.]),
                None, None, np.ones(2, dtype=bool), defaultdict(set), np.array([0, 1]), np.zeros(2, dtype=int),
                np.array([[0, 1, 2], [2, 3, 4]]), known, budget)
        return maximum, crest, budget

    def test_valid_upper_locus_and_both_same_layer_witnesses(self):
        value, crest, work = self.read()
        self.assertEqual((value["location"], value["outward_above_own_chord_mm"]), ("interior", .25))
        self.assertEqual(crest["status"], "measured")
        self.assertEqual(crest["flanks"]["toward_center"]["drop_mm"], .15)
        self.assertEqual(work.nasal_half_extra_witnesses, 2)

    def test_obscured_peak_makes_both_readings_unknown(self):
        value, crest, _ = self.read(obstruct_at=-1)
        self.assertEqual(value, crest)
        self.assertEqual(value, {"status": "unknown", "reason": "angle_foreign_first_layer"})

    def test_obscured_shoulder_preserves_measured_maximum_only(self):
        value, crest, _ = self.read(obstruct_at=0)
        self.assertEqual(value["status"], "measured")
        self.assertEqual(crest, {"status": "unknown", "reason": "angle_foreign_first_layer"})

    def test_native_face_substitution_stops_numeric_claim(self):
        value, crest, _ = self.read(substitute_at=-1)
        self.assertEqual(value, crest)
        self.assertEqual(value, {"status": "unknown", "reason": "front_native_span_mismatch"})

    def test_exact_interior_height_can_lack_a_resolvable_second_flank(self):
        value, crest, _ = self.read(center_level=".242")
        self.assertEqual(value["status"], "measured")
        self.assertEqual(crest, {"status": "unknown", "reason": "two_flank_drops_above_resolution_unverified"})


if __name__ == "__main__":
    unittest.main()
