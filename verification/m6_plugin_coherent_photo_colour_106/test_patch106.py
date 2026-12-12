"""Synthetic support controls. No access to source material, forecasts or oracle."""
import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"human_eye_plugin"))
import local_refine_photo_patch as patch
import local_refine_photo_estimate as core


def always():
    return None


def line(values, contributions=None, hints=None):
    cells = {(i,0) for i in range(len(values)) if values[i] is not None}
    graph = {p:set(patch.neighbours(p)) & cells for p in cells}
    evidence = {p:np.tile([12.,0,-10.],(2,1)) for p in cells}
    if hints:
        evidence.update(hints)
    colours = {p:np.array([values[p[0]],110,110]) for p in cells}
    rows, groups, conflict = patch.proposals(contributions or {(0,0):[6,0,-5]}, evidence,
                                              cells, graph, colours, always)
    return {xy[0]: (v.tolist(),d) for xy,(_,v,d,_) in rows.items()}, groups, conflict


class LocalPatch(unittest.TestCase):
    def test_no_hop_over_missing_or_mismatched(self):
        self.assertEqual(set(line([100,101,100,103])[0]), {0,1,2})
        self.assertEqual(set(line([100,None,100,103])[0]), {0})
        self.assertEqual(set(line([100,140,100])[0]), {0})
        for readings in ([[10,0,-10],[-1,0,-10]], [[10,0,-10],[0,0,-10]],
                         [[10,0,-10],[1,0,-1]]):
            self.assertEqual(set(line([100,100,100], hints={(1,0):np.array(readings)})[0]),{0})

    def test_no_borrowing_or_bridge(self):
        groups = {(0,0):[5,0,-5], (4,0):[7,0,-4]}
        rows, _, conflicts = line([100]*5, groups)
        self.assertEqual(conflicts,1)
        self.assertEqual(set(rows),{0,1,3,4})
        self.assertEqual(rows[1],([5,0,-5],1))
        self.assertEqual(rows[3],([7,0,-4],1))

    def test_median_contains_zero_and_truncates_toward_zero(self):
        rows, _, _ = line([110]*3,{(0,0):[9,0,-5],(1,0):[0,0,-6]})
        self.assertEqual(rows[0],([4,0,-5],0))
        self.assertEqual(rows[2],([4,0,-5],1))
        self.assertEqual(line([100]*2,{(0,0):[5,0,0],(1,0):[-6,0,0]})[0],{})

    def test_exact_uv_and_native_edge_required(self):
        xy = {(0,0):[0], (1,0):[1]}
        owners = {(0,0):0,(1,0):1}
        m = dict(uv=np.array([[0,0],[1,0],[0,1],[1,0],[1,1],[0,1]],dtype=float),
                 faces=np.array([[0,1,2],[1,3,2]]),loops=np.arange(6).reshape(2,3))
        def connected():
            return (1,0) in patch.links(m,(2,1),xy,owners,always)[1][0,0]
        self.assertTrue(connected())
        m["faces"][1,0] = 4
        self.assertFalse(connected())
        m["faces"][1,0] = 1
        m["uv"][3,0] -= 2.**-20
        self.assertFalse(connected())
        usable,_ = patch.links(m,(2,1),{(0,0):[0,1]},owners,always)
        self.assertFalse(usable)

    def test_bilinear_pixel_centres(self):
        rgb = np.array([[[0,10,0],[10,20,30]],[[30,10,5],[20,30,25]]],dtype=float)
        self.assertEqual(patch.sample(rgb,np.array([[.5,.5],[1.,1.]])).tolist(),
                         [[0,10,0],[15,17.5,15]])
        with self.assertRaises(ValueError):
            patch.sample(rgb,np.array([[0.,1.]]))

    def test_old_seed_rule(self):
        signals = np.tile([9,-8,16],(1,2,9,1))
        signals[0,1,6,0] = 7
        self.assertEqual(core.step(signals).tolist(),[[0,-4,8]])

    def test_only_a_measured_regression_permits_one_retry(self):
        row = {"regions":{"whole":{"max_error_increase_dn":0}}}
        forecast = {"status":"measured", "photo_estimate":True, "views":{"front":row, "oblique":row},
                    "renders_completed":4, "render_process":{}}
        self.assertIsNone(patch.halving_evidence(forecast))
        row["regions"]["whole"]["max_error_increase_dn"] = 1
        self.assertIsNone(patch.halving_evidence(dict(forecast,status="unknown")))
        self.assertIsNone(patch.halving_evidence(dict(forecast,photo_estimate=False)))
        self.assertIsNotNone(patch.halving_evidence(forecast))
        self.assertIsNone(patch.halving_evidence(dict(forecast,uniform_half={})))

    def test_uniform_halving_preserves_support(self):
        before = np.full((2,3,4),80,dtype=np.uint8)
        after = before.copy()
        after[0,0:2,:3] = [75,87,80]
        fp = {"coherent_support":{"components":[{"step_rgb":[-5,7,0]}]},
              "proposed":[{"component":0, "delta_rgb":[-5,7,0], "texel_top_left":[x,1]} for x in (0,1)]}
        trial = {"before":before, "after":after, "footprint":fp}
        self.assertTrue(patch.halve(trial))
        for row in fp["proposed"]:
            self.assertEqual(row["full_delta_rgb"],[-5,7,0])
            self.assertEqual(row["delta_rgb"],[-2,3,0])
        self.assertEqual(after[0,:,:3].tolist(),[[78,83,80],[78,83,80],[80,80,80]])
        self.assertTrue((before == 80).all())
        with self.assertRaises(ValueError):
            patch.halve(trial)


if __name__ == "__main__":
    unittest.main(verbosity=2)
