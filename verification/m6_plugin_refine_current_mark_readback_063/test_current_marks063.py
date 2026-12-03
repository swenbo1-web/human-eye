"""Check wire-safe flags and fail-closed sparse point observations."""

import json
from types import SimpleNamespace
from unittest import TestCase

import numpy as np

from human_eye_plugin.local_refine_prestroke import _marks


class CurrentMarkTest(TestCase):
    def setUp(self):
        self.scope = {"original": SimpleNamespace(world=np.zeros((3, 3))),
                      "direction": np.array([0., 0., 1.]), "metres": .001}
        self.live = SimpleNamespace(world=np.array([[.02, 0., .2]] * 3))
        self.point = {"triangle": 42, "vertices": [0, 1, 2], "barycentric": [.6, .3, .1],
                      "visibility": {"status": "verified"},
                      "interval_mm": [np.float64(.27), np.float64(.39)]}

    def test_actual_dose_and_two_different_tolerance_checks_encode_for_stdio(self):
        marks = _marks([self.point], self.scope, self.live)
        mark, = json.loads(json.dumps(marks, allow_nan=False))
        self.assertAlmostEqual(mark["actual_outward_since_bind_mm"], .2)
        self.assertAlmostEqual(mark["actual_lateral_since_bind_mm"], .02)
        lo, hi = mark["actual_remaining_to_authored_interval_mm"]
        self.assertAlmostEqual(lo, .07)
        self.assertAlmostEqual(hi, .19)
        self.assertIs(mark["lower_endpoint_within_arrival_tolerance"], True)
        self.assertIs(mark["whole_interval_within_arrival_tolerance"], False)

    def test_blocked_point_has_no_real_displacement_or_authored_residual(self):
        blocked = {**self.point, "visibility": {"status": "unknown", "view_issues": {"front": "foreground_first_hit"}}}
        mark, = _marks([blocked], self.scope, self.live)
        self.assertEqual(mark["visibility"], blocked["visibility"])
        self.assertNotIn("actual_outward_since_bind_mm", mark)
        self.assertNotIn("actual_remaining_to_authored_interval_mm", mark)

    def test_lost_authored_goal_does_not_erase_an_observed_surface_displacement(self):
        point = {key: value for key, value in self.point.items() if key != "interval_mm"}
        mark, = _marks([point], self.scope, self.live)
        self.assertAlmostEqual(mark["actual_outward_since_bind_mm"], .2)
        self.assertNotIn("actual_remaining_to_authored_interval_mm", mark)
