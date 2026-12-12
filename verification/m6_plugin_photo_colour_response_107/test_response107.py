"""Synthetic completeness and retained-direction tests, without any scene or label."""
from copy import deepcopy
from pathlib import Path
import unittest
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"human_eye_plugin"))
import local_refine_photo_patch as patch
import local_refine_colour_surround as optics


def frame(n=1,channel=1):
    a=np.full((1,n,3),22,dtype=np.uint8)
    b=a.copy()
    if channel is not None:
        b[:,:,channel]+=1
    scores=optics.compare_arrays(a,b,a)
    return dict(regions={"whole":scores},**optics.channel_evidence(a,b,a,scores))


def sample():
    before=np.full((1,3,4),77,dtype=np.uint8)
    delta=[11,-7,6]
    after=before.copy()
    after[:,:,:3]+=np.asarray(delta).astype(np.uint8)
    rows=[dict(texel_top_left=[x,0],hops=x,component=0,delta_rgb=list(delta),
               from_top_left=[x-1,0] if x else None) for x in range(3)]
    fp={"proposed":rows,"coherent_support":{"components":[{"step_rgb":delta}]}}
    token=dict(footprint=fp,before=before,after=after)
    data={(0,0):delta}, {}, {(x,0):np.tile([20.,-14.,12.],(2,1)) for x in range(3)}
    return token, data, {"initial_views":{"front":frame(5),"oblique":frame(9,None)}}


class TestResponse(unittest.TestCase):
    def test_complete_orthogonal_counts_even_without_sparse_examples(self):
        token,data,initial=sample()
        initial["initial_views"]["front"]=frame(420)
        self.assertIsNone(initial["initial_views"]["front"]["regressions_xy"])
        self.assertTrue(patch.halve(token,initial,data))
        self.assertEqual(initial["kept_channel"],"G")
        self.assertTrue(np.all(token['after'][0,:,:3]==[82,77,80]))
        with self.assertRaises(ValueError):
            patch.halve(token,initial,data)

    def test_single_view_or_truncated_count_or_conflict(self):
        for mode in ("omitted","short","different","false"):
            token,data,initial=sample()
            v=initial["initial_views"]
            if mode=="omitted":
                del v["oblique"]
            elif mode=="short":
                v["front"]["regression_counts_rgb"]=[0,3]
            elif mode=="different":
                v["front"]["regression_counts_rgb"]=[0,2,0]
            else:
                v["front"]["regression_counts_rgb"]=[0,True,0]
            with self.assertRaises(ValueError):
                patch.halve(token,initial,data)

    def test_both_views_union_multiple_blocks_or_insufficient_channels_preserve_a(self):
        a={"front":frame(2,0),"oblique":frame(5,2)}
        g=[{"step_rgb":[6,8,4]}]
        self.assertIsNone(patch.response_choice(a,g))
        a["oblique"]=frame(3,None)
        for groups in (g*2,[{"step_rgb":[0,8,4]}],[{"step_rgb":[1,8,4]}],[{"step_rgb":[4,-1,1]}]):
            self.assertIsNone(patch.response_choice(a,groups))
        self.assertEqual(patch.response_choice(a,g),0)
        a["front"]=frame(2,None)
        self.assertIsNone(patch.response_choice(a,g))

    def test_direction_proof_failures_cannot_drop_cells_or_install_a_fallback(self):
        for mode in ("missing","opposite","faint","nan","gamut","edge","jump"):
            token,data,initial=sample()
            evidence=data[2]
            if mode=="missing":
                del evidence[2,0]
            if mode=="opposite":
                evidence[1,0][0,0]=-1
            if mode=="faint":
                evidence[2,0][1,:]=.001
            if mode=="nan":
                evidence[2,0][1,2]=np.nan
            if mode=="gamut":
                token["before"][0,0,2]=254
            if mode=="edge":
                token["before"][0,1,0]=118
            if mode=="jump":
                token["footprint"]["proposed"][-1]["from_top_left"]=[0,0]
            prior=deepcopy(token)
            self.assertFalse(patch.halve(token,initial,data),mode)
            self.assertEqual(initial["stop"],"photo_adjusted_direction_unverified")
            self.assertEqual(token["footprint"],prior["footprint"])
            self.assertTrue(np.array_equal(token["after"],prior["after"]))

    def test_zero_remaining_step_and_no_improvement(self):
        token,data,initial=sample()
        token["footprint"]["coherent_support"]["components"][0]["step_rgb"]=[1,-1,1]
        self.assertFalse(patch.halve(token,initial,data))
        zero=frame(3,None)
        self.assertIsNone(patch.halving_evidence(dict(status="measured",photo_estimate=True,
                                                    views=dict(front=zero,oblique=zero))))


if __name__=="__main__":
    unittest.main(verbosity=2)
