"""Small synthetic unit checks independent of asset values. Use the tested product checkout."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"human_eye_plugin"))
import local_refine_colour_surround as sr
import local_refine_photo_estimate as estimates


def forecast(front, oblique):
    rows = {v: {"regressions_xy": w} for v,w in (("front",front), ("oblique",oblique))}
    return {"status":"measured", "views":rows, "render_process":{}, "renders_completed":4}


class TestPhotoGuard(unittest.TestCase):
    def setUp(self):
        before = np.zeros((3,3,4), dtype=np.uint8)
        after = before.copy()
        after[2,0,:3] = 2
        after[0,1,:3] = 3
        self.t = {"texel_count":2, "faces":[2,3,4], "before":before,"after":after,
                  "footprint":{"proposed":[{"texel_top_left":[0,0],"native_faces":[2,3]},
                                           {"texel_top_left":[1,2],"native_faces":[3,4]}],
                               "proposed_texels":2, "retained":[], "reasons":{}, "estimates_not_applied":1,
                               "photo_border_guard_px":2.}}
        self.bounds = {(0,0):{"front":((0,2),(0,2)), "oblique":((Fraction(13,2),7),(6,8))},
                       (1,2):{"front":((10,12),(10,12)), "oblique":((16,18),(8,10))}}

    def test_only_oblique_boundary_witness(self):
        proof = sr.screen_forecast(self.t,self.bounds,forecast([[50,60]],[[4,6]]))
        self.assertEqual(proof["drop_xy"], [(0,0)])
        self.assertEqual(proof["unassigned_pixels"], [["front",50,60]])
        replica = deepcopy(self.t)
        for t in (self.t,replica):
            sr.restrict_estimate(t, proof)
            self.assertEqual(t["faces"],[3,4])
            self.assertEqual(t["texel_count"],1)
            self.assertEqual(t["footprint"]["estimates_not_applied"],2)
            self.assertEqual(t["after"][0,1].tolist(),[3,3,3,0])
            self.assertEqual(int(t["after"][2,0].sum()),0)
            self.assertEqual(int(t["before"].sum()),0)
            with self.assertRaises(ValueError):
                sr.restrict_estimate(t,proof)
        self.assertEqual(self.t["footprint"],replica["footprint"])

    def test_no_extrapolation_to_unmatched_and_unknown(self):
        for f in ({"status":"unknown"}, forecast(None,[[5,6]]),forecast([],[]),
                  forecast([[50,60]],[]), forecast([[0,1],[11,11]],[])):
            self.assertIsNone(sr.screen_forecast(self.t,self.bounds,f))
        self.assertEqual(self.t["texel_count"],2)

    def test_sign_and_weakest_evidence(self):
        signal = np.zeros((1,2,9,3),dtype=np.int16)
        signal[:]=[18,-10,21]
        signal[0,1,8]=[8,-9,-12]
        self.assertEqual(estimates.step(signal).tolist(),[[4,-4,0]])
        signal[0,0,0]=[7,0,24]
        self.assertEqual(estimates.step(signal).tolist(),[[0,0,0]])

    def test_single_channel_blocks_both_policies(self):
        pixel = np.array([[[10,20,30]]], dtype=np.uint8)
        ref = np.array([[[12,16,30]]],dtype=np.uint8)
        candidate = np.array([[[12,18,31]]],dtype=np.uint8)
        row = sr.compare_arrays(pixel,candidate,ref)
        self.assertEqual(row["mixed_channels"],1)
        self.assertEqual(row["max_error_increase_dn"],1)
        frame = {"regions":{"whole":row, "outside_box":{"changed_pixels":0}}}
        summary = {"photo_estimate":True, "status":"measured", "views":{"front":frame,"oblique":frame},
                   "material":{"proposed_texels":1,"verified_outside_selection_texel_writes_in_candidate":0}}
        self.assertFalse(any(v["met"] for v in sr.protection_options(summary,"front").values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
