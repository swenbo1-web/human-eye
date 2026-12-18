"""Algebra and falsification tests independent of the collection and of a numerical optimiser."""
from pathlib import Path
from fractions import Fraction as F
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from stroke_tests import flat
from stroke import Problem,encode,normals,evaluate,area,mass_error
import agreement as a
import agreement_bound as b


def variant(j):
    q=j.target.copy()
    x,y=j.mm[:,:2].T
    ratio=1.+.11*np.cos(.41*x-.83*y)
    q[:,2]=(q[:,2]*ratio).astype("f")
    return Problem(j.xyz,q,j.tri,np.flatnonzero(j.moving),j.support,j.sign)


class Check(unittest.TestCase):
    def test_eligibility(self):
        self.assertRaises(ValueError,b.models,[flat(),flat(-1)])
        self.assertRaises(ValueError,b.models,[flat()])
        j=flat()
        k=variant(j)
        k.xyz=k.xyz.copy()
        k.xyz[0,1]+=.001
        self.assertRaises(ValueError,b.models,[j,k])
        k=variant(j)
        k.tri=k.tri.copy()
        k.tri[[22,25]]=k.tri[[25,22]]
        self.assertRaises(ValueError,b.models,[j,k])

    def test_derivative_and_upper(self):
        rng=np.random.default_rng(41)
        for sign in (1,-1):
            j=flat(sign)
            ids=j.free
            for _ in range(12):
                p=j.hi*rng.uniform(.01,.85,len(ids))
                def direct(v):
                    residual=j.demand.copy()
                    residual[ids]-=v
                    return j.initial-mass_error(residual,j.patch,j.areas)
                g,c=a.scoring(j,ids,p)
                self.assertLess(abs(g@p+c-direct(p)),1.e-12)
                fixed,r=b.tangent(j,set(ids),dict(zip(ids,p)))
                self.assertLess(abs(float(fixed)-c),1.e-12)
                self.assertLess(max(abs(float(r[i])-s)for i,s in zip(ids,g)),1.e-12)
                h=rng.random(len(p))-.5
                eps=1.e-5
                self.assertAlmostEqual(float(g@h),(direct(p+eps*h)-direct(p-eps*h))/(2*eps),places=9)
                for _ in range(20):
                    q=j.hi*rng.random(len(p))
                    self.assertGreaterEqual(float(fixed+sum(r[i]*F(v) for i,v in zip(ids,q)))+1.e-13,direct(q))

    def test_interval_projection(self):
        j=flat()
        k=variant(j)
        y=encode(j,.14*j.hi)
        data=b.uniform_terms([j,k],y)
        diff=j.motion(y)
        for n in range(8):
            lower=b.blend_lower(data,F(n,8),F(n+1,8))
            for t in np.linspace(n/8,(n+1)/8,19):
                goal=j.goal+t*(k.goal-j.goal)
                target_area=area(goal,j.patch)
                r=goal[:,2]-j.mm[:,2]
                score=mass_error(r,j.patch,target_area)-mass_error(r-diff,j.patch,target_area)
                self.assertGreaterEqual(score+1.e-13,float(lower))
            rev=b.blend_lower(b.uniform_terms([k,j],y),1-F(n+1,8),1-F(n,8))
            self.assertEqual(lower,rev)
        lo,hi=b.gain(j,y).values()
        self.assertTrue(lo<=j.statistics(y)["improved_mm"]<=hi)

    def test_normals_interpolation(self):
        rng=np.random.default_rng(4154)
        v=rng.normal(size=(4,4096,3))
        v[:,:,2]=1.
        p,q,r,s=v
        direction=q/np.linalg.norm(q,axis=1)[:,None]-p/np.linalg.norm(p,axis=1)[:,None]
        both=((direction*r).sum(axis=1)>=0)&((direction*s).sum(axis=1)>=0)
        self.assertGreater(both.sum(),500)
        for t in np.linspace(0,1,39):
            n=r+t*(s-r)
            # Compare with a separately normalized cosine.
            n/=np.linalg.norm(n,axis=1)[:,None]
            cos=lambda a:(a*n).sum(axis=1)/np.linalg.norm(a,axis=1)
            self.assertTrue(np.all(cos(q)[both]>=cos(p)[both]))

    def test_corrupt_weights(self):
        j=flat()
        obj=dict(objective=[dict(side=0,probe={},weight=1)],face=[])
        self.assertGreater(b.upper([j,j],obj)["upper_mm"],0.)
        obj['objective'][0]['weight']=-1.
        self.assertRaises(ValueError,b.upper,[j,j],obj)
        obj['objective'][0]['weight']=1.
        obj['face']=[dict(side=0,face=int(j.support[3]),w=[0.,1.,1.],weight=-.5)]
        self.assertRaises(ValueError,b.upper,[j,j],obj)
        obj['face'][0].update(weight=.1,face=10000)
        self.assertRaises(ValueError,b.upper,[j,j],obj)


if __name__=="__main__":
    unittest.main()
