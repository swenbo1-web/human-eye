"""Quality bounds and the difference between a feasibility proof and a lower bound."""
from types import SimpleNamespace
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from human_eye_plugin._strip_geometry import Unproved
from human_eye_plugin.reference_residual import assess_residual, excess_area_mm2
from human_eye_plugin.reference_surface_plan import BASE, compact_study


def estimate(d0,d1, *, peak=.6, total=16.):
    return assess_residual(before=np.array(d0),remaining=np.array(d1),
        moving=[0,1],faces=np.array([[0,1,2]]),historical_areas_mm2=np.array([4.]),
        scope=SimpleNamespace(peak_mm=peak,total_mm=total,repeat_mm=.021))


class Residual(unittest.TestCase):
    def test_tolerance_is_inclusive(self):
        for d in (.105,-.105,0.):
            self.assertEqual(excess_area_mm2(np.full((1,3),d),np.array([4.])),0.)

    def test_one_peak(self):
        self.assertAlmostEqual(excess_area_mm2(np.array([[0.,.21,0.]]),np.array([4.])),1.)

    def test_both_tails(self):
        self.assertAlmostEqual(excess_area_mm2(np.array([[-.21,0.,.21]]),np.array([4.])),1.)

    def test_order_and_sign(self):
        field=np.array([[0.,.21,.21],[0.,0.,.21],[-.23,-.1,.74]])
        weights=np.array([12.,8.,1.])
        self.assertAlmostEqual(excess_area_mm2(field[:2],weights[:2]),11.)
        self.assertAlmostEqual(excess_area_mm2(field,weights),excess_area_mm2(-field[:,::-1],weights))

    def test_bad_area(self):
        for q in (0.,float("nan"),-1.):
            with self.assertRaises(Unproved):
                excess_area_mm2(np.zeros((1,3)),np.array([q]))

    def test_independent_peak_and_sum(self):
        row=estimate([.81,.19,0.],[.35,.13,0.],peak=.6,total=.65)
        self.assertEqual(row["status"],"partial_only_under_limits")
        self.assertEqual(row["insufficient_limits"],["peak_mm","total_mm"])
        self.assertAlmostEqual(row["necessary_minimum"]["total_mm"],.79)
        self.assertAlmostEqual(row["shortfall"]["peak_mm"],.105)
        self.assertAlmostEqual(row["shortfall"]["total_mm"],.14)
        self.assertLess(row["remaining_excess_mm2"],row["before_excess_mm2"])

    def test_not_sufficient(self):
        row=estimate([.7,.5,.01],[.44,.3,.01])
        self.assertEqual(row["status"],"outside_tolerance_feasibility_unknown")
        self.assertEqual(row["insufficient_limits"],[])
        self.assertEqual(row["direction_toward_reference"],"toward_front_camera")

    def test_maximum_controls_entire_triangle(self):
        row=estimate([-.51,-.25,.01],[-.105,-.03,.01])
        self.assertEqual(row["status"],"within_reference_tolerance")
        self.assertEqual(row["direction_toward_reference"],"away_from_front_camera")
        self.assertEqual(row["remaining_excess_mm2"],0.)

    def test_estimate_cannot_move_a_fixed_corner_or_overshoot(self):
        for v in ([.23,.08,.003],[.23,-.08,.01],[.46,.1,.01]):
            with self.assertRaises(Unproved):
                estimate([.45,.25,.01],v)

    def test_ambiguous_sign_has_no_result(self):
        with self.assertRaises(Unproved):
            estimate([.4,-.2,.01],[.2,-.1,.01])

    def test_failure_keeps_new_and_historical_sources_distinct(self):
        for key in ("current_visibility","historical_visibility","estimated_visibility"):
            note=compact_study(dict(BASE,status="unknown",reason="front_occluded",report={"stage":key}))
            self.assertIsNone(note["candidate"])
            self.assertEqual(note["report"]["stage"],key)
            self.assertEqual(note["reference"],"unconfirmed")
            self.assertFalse(note["trial_authorized"] or note["geometry_edit_authorized"])


if __name__=="__main__":
    unittest.main()
