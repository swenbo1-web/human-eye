"""Deterministic arithmetic controls, independent of stored study inputs."""
import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"human_eye_plugin"))
import local_refine_photo_direction as d


def test_input(condition=1., opposite=False, rank=True):
    current=np.array([[123,120,150],[112,135,154]])
    rows=[dict(texel_top_left=[i,0],delta_rgb=[0,12,-8],hops=i,component=0,
               from_top_left=[0,0] if i else None) for i in range(len(current))]
    H=np.repeat(np.diag([1.,1./condition]),6,axis=0)
    full=d.linear(current+np.array([0,12,-8]))-d.linear(current)
    correction=d.linear(current+[13,10,-9])-d.linear(current)
    batches=[]
    centre=[]
    for k in range(2):
        h=H.copy()
        if not rank and k:
            h[:,1]=h[:,0]
        base=np.tile([.24,.25,.30],(len(h),1))
        response=h@full
        ref=h@correction
        readings=current+[13,10,-9]
        if opposite and k:
            readings[0,1]=100
        centre.append(np.stack([current,readings],axis=1))
        batches.append(dict(H=h,now=d.encode(base),base=base,full=d.encode(base+response),
                            historical=d.encode(base+ref)))
    return d.invert(rows,current,np.stack(centre,axis=1),batches,lambda: None)


class TestSystem(unittest.TestCase):
    def test_unexcited(self):
        a=test_input()
        self.assertTrue(a["eligible"])
        self.assertEqual(a["channels"][0]["status"],"unknown_gain")
        self.assertTrue(all(v[0]==0 and v[1]>0 and v[2]<0 for v in a["estimates"]["final"]))
        self.assertAlmostEqual(a["channels"][1]["response"][0]["gain"],1.)
        self.assertFalse(a["channels"][1]["refit"])

    def test_rank_one_view(self):
        a=test_input(rank=False)
        self.assertEqual(a["sampling"]["oblique"]["rank"],1)
        self.assertEqual(a["sampling"]["joint"]["rank"],2)
        self.assertFalse(a["eligible"])

    def test_condition(self):
        self.assertTrue(test_input(9.99)["eligible"])
        self.assertFalse(test_input(10.01)["eligible"])

    def test_conflict(self):
        a=test_input(opposite=True)
        self.assertTrue(a["channels"][1]["refit"])
        self.assertEqual(a["estimates"]["final"][0][1],0)
        self.assertNotEqual(a["estimates"]["calibrated"][0][1],0)
        self.assertEqual(a["estimates"]["center"][0][1],0)

    def test_one_row_or_negative(self):
        self.assertIsNone(d.gain(np.eye(3),np.array([0.,0.,1.]),np.ones(3))["gain"])
        self.assertIsNone(d.gain(np.eye(3),np.ones(3),-np.ones(3))["gain"])


if __name__=="__main__":
    unittest.main()
