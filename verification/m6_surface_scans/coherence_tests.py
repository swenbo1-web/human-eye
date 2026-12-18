"""Adversarial small checks on dyadic grids, blend corners and compensators."""
from fractions import Fraction as F
from pathlib import Path
from itertools import product
import sys
import random
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from normal_tests import hill
import lattice as lt
import lattice_audit as la
import coherence as co
import agreement as ag
import mixture as mix
import mixture_bound as mb
from stroke import encode


class Tiny(unittest.TestCase):
    def test_single_precision_by_enumeration(self):
        rng=random.Random(402)
        for _ in range(1024):
            offsets=[]
            for i in range(rng.randint(1,5)):
                offset=rng.choice((-1,1))*(2**rng.randrange(18,34)+rng.randrange(-256,257))
                offset=offset//lt.spacing(offset)*lt.spacing(offset)
                offsets.append(offset)
            cap=rng.randint(0,300)
            v=lt.shift_ranges(offsets,cap)
            actual=[k for k in range(cap+1)if all(la.representable(x+k)for x in offsets)]
            self.assertEqual(actual,sorted({k for a,b,s in v for k in range(a,b+1,s)}))
            self.assertEqual(actual[-1],la.scan(offsets,cap)[0])
            self.assertEqual(actual[-1],lt.floor_at(v,cap))

    def test_steep_range_and_sign(self):
        rng=np.random.default_rng(37)
        for _ in range(500):
            offsets=[lt.integer(v)for v in rng.uniform(-1,1,rng.integers(2,9)).astype('f')]
            cap=lt.integer(np.float32(rng.uniform(0,2)))
            domains=[lt.shift_ranges(offsets+[0]*k,cap) for k in (0,1)]
            a,b=[v[-1][1]for v in domains]
            self.assertGreater(la.check(offsets,cap,a,b),0)

    def test_domains(self):
        for r in [F(0),F(1,8),F(1,2),F(1)]:
            pts=co.triples(r)
            self.assertEqual(len(pts),2 if not r else 8 if r==1 else 14)
            self.assertTrue(all(max(t)-min(t)<=r.numerator for t in pts))
            grid=[t for t in product(range(9),repeat=3) if max(t)-min(t)<=8*r]
            for c in product(range(-2,3),repeat=3):
                self.assertEqual(max(sum(v*w for v,w in zip(t,c)) for t in pts)*8,
                       max(sum(v*w for v,w in zip(t,c)) for t in grid)*r.denominator)

    def test_flat_target_in_a_face(self):
        for sign in (-1,1):
            both=(hill(.15,sign),hill(.05,sign))
            for r in [F(0),F(1,8),F(1)]:
                m=co.Atlas(both,r)
                layout=lt.Layout(m)
                self.assertFalse(layout.eligible)
                self.assertTrue(layout.receipt['equality_faces'])
                y=encode(both[0],np.array([.01]))
                self.assertTrue(m.violations(y))
                self.assertFalse(m.violations(ag.zero(both[0])))
                result=m.bounds(dict(objective=[],face=[]),layout)
                self.assertEqual(result['upper_mm'],0.)

    def test_attack_against_ledger(self):
        m=co.Atlas((hill(.25),hill(.2)),F(1,4))
        y=encode(m.jobs[0],np.array([.03]))
        self.assertFalse(m.violations(y))
        f=next(iter(m.rows))
        invalid={"k":"1/5","compensation":{str(f):[7,0,0]}}
        with self.assertRaises(ValueError):
            m.verify_energy(y,invalid)
        with self.assertRaises(ValueError):
            m.bounds(dict(objective=[dict(weight=-1,side=1,probe={})]))
        with self.assertRaises(ValueError):
            m.bounds(dict(objective=[dict(weight=1,side=1,probe={})],
                          face=[dict(weight=-1,face=f,code=0,w=[0.,0.,1.])]))
        ok=m.bounds(dict(objective=[dict(weight=1,side=1,probe={})],face=[]))
        self.assertGreaterEqual(ok['upper_mm'],m.jobs[1].statistics(y)['improved_mm'])

    def test_cube_reconciliation(self):
        for u,v in [(.25,.2),(.16,.07),(.03,.04)]:
            jobs=(hill(u),hill(v))
            j=jobs[0]
            m=co.Atlas(jobs,F(1))
            views=mix.assignments(jobs)
            self.assertEqual(m.closure()['remaining'],mb.closure(jobs,views)['remaining'])
            for depth in [0.,.001,.01,.03]:
                y=encode(j,np.array([depth]))
                fails={f for f,code in m.violations(y)}
                self.assertEqual(fails,{r[0]for r in mix.data(jobs,y) if mix.contrast(r)})
                self.assertEqual(fails,{f for q in views for f in ag.fp.progress(q,ag.zero(q),y)['worse_faces']})


if __name__=="__main__":
    unittest.main()
