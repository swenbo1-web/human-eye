"""Deterministic analytical cross-checks. No scan or installed application needed."""
from pathlib import Path
import sys
import unittest
import math
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import cones
import trajectory as tr
import duality as du
from stroke import (Problem,encode,admissible,evaluate,rank,unrank,restrict,
                    angle,normals,mass_error,press)
from fractions import Fraction as F


def flat(sign=1):
    n = 9
    xy = np.array([(i,j) for j in range(n) for i in range(n)],dtype=float)
    xy -= 4
    xyz = np.c_[xy,np.zeros(n*n)]
    r2 = np.sum(xy**2,axis=1)
    z = sign*.4*np.maximum(1.-r2/12,0)
    goal = np.c_[xy,z]
    tri = []
    for j in range(n-1):
        for i in range(n-1):
            t = j*n+i
            tri.extend(((t,t+1,t+n+1),(t,t+n+1,t+n)))
    tri = np.array(tri,dtype=np.int32)
    moving = abs(z)>.021
    ids = np.flatnonzero(moving[tri].any(axis=1))
    return Problem((xyz*.001).astype("f").astype("d"),(goal*.001).astype("f").astype("d"),
                   tri,np.flatnonzero(moving),ids,sign)


class Checks(unittest.TestCase):
    def test_edge_formula_and_global_minorant(self):
        rng = np.random.default_rng(5704)
        negative = obtuse = 0
        for _ in range(5000):
            p = rng.uniform(-5,5,3)
            z = rng.uniform(-8,8,3)
            l = rng.uniform(.1,3.)
            x = [[0.,0.],[l,0.],[.1,l],[.3,-l]]
            g,t = cones.transform(np.array(x))
            # Compare against direct oriented 3D cross products.
            v = np.c_[x,[0.,p[0],p[1]+p[2]+.1*p[0]/l,-p[1]+p[2]+.3*p[0]/l]]
            ns = normals(v,np.array([[0,1,2],[1,0,3]]))
            theta0 = math.acos(float(np.clip(ns[0]@ns[1],-1.,1.)))
            self.assertLess(np.max(abs(t@v[:,2]-p)),1e-10)
            s = math.hypot(l,p[0])
            phi = math.atan2(2*s*abs(p[2]),s*s+p[1]**2-p[2]**2)
            self.assertAlmostEqual(phi,theta0,places=9)
            theta = rng.uniform(.1,3.)
            s,c,a,b = cones.constants(g,p,theta)
            actual_s = math.hypot(l,z[0])
            actual = math.sqrt((1+c*c)*actual_s**2+z[1]**2)-c*actual_s
            lower = a*((g+p[0]*z[0])/s if a>=0 else s+abs(z[0]-p[0]))+b*z[1]
            negative += int(a<0)
            obtuse += int(theta>math.pi/2)
            self.assertLessEqual(lower,actual+1e-12)
            beta = math.atan2(2*actual_s*abs(z[2]),actual_s**2+z[1]**2-z[2]**2)
            self.assertEqual(beta<=theta,abs(z[2])<=actual)
        self.assertGreater(negative,100)
        self.assertGreater(obtuse,2000)

    def test_rank_and_extreme_encoding(self):
        rng = np.random.default_rng(214)
        raw = np.r_[np.linspace(-.1,.1,101),np.ldexp(rng.normal(size=10000),
                           rng.integers(-128,-5,10000))].astype("f")
        raw = np.sort(raw)
        self.assertTrue(np.all(np.diff(rank(raw))>=0))
        self.assertTrue(np.array_equal(unrank(rank(raw)).view("u4"),raw.view("u4")))
        for sign in (-1,1):
            dst = rng.uniform(-1e-10,1e-10,len(raw)).astype("f").astype("d")
            u = -sign*abs(raw.astype("d"))-.001*sign
            u = u.astype("f").astype("d")
            y = restrict(u,dst,dst.astype("f"),sign)
            self.assertTrue(np.all((evaluate(u,y)-dst)*sign<=0))
            self.assertTrue(np.all((y.astype("d")-dst)*sign<=0))
            self.assertTrue(np.all((y.astype("d")-u)*sign>=0))

    def test_held_set_and_quadratic(self):
        for sign in (1,-1):
            p = flat(sign)
            self.assertFalse(np.any(p.protected[p.tri[p.actual_faces]]))
            self.assertGreater(len(p.free),1)
            h,g = p.quadratic()
            self.assertGreater(np.linalg.eigvalsh(h).min(),0)
            for i in range(11):
                key = encode(p,p.hi*(i/10))
                info = p.statistics(key)
                x = p.motion(key)[p.free]
                self.assertAlmostEqual(info['rms_mm']**2,p.initial**2+g@x+.5*x@h@x,places=13)
                self.assertTrue(info['fixed_and_support_ok'])
                self.assertEqual(info['protected_incident_faces_tilted'],0)
                if tr.proof(p,key)["ok"]:
                    for f in np.linspace(0,1,41):
                        v = p.mm.copy()
                        v[:,2] = evaluate(p.xyz[:,2],key,f)*1000.
                        self.assertLessEqual(max(p.bends(normals(v,p.tri))-p.old_bend),8.)
                if i==10:
                    self.assertFalse(tr.proof(p,key)["ok"])
            mask = p.protected.copy()
            i = p.free[len(p.free)//2]
            mask[i] = True
            forced = press(p.mm,p.tri,mask)
            self.assertTrue(np.all(forced[p.tri[(p.tri==i).any(axis=1)]]))
            bad = encode(p,p.hi*.01)
            bad[np.flatnonzero(p.protected)[0]] = .1
            with self.assertRaises(ValueError):
                tr.proof(p,bad)

    def test_bernstein_midpoint_and_bad_middle(self):
        # A scalar quartic has nonnegative endpoints but crosses below zero.
        self.assertFalse(tr.signs([1,1,1],[1,-2,-5,-2,1],True))
        self.assertTrue(tr.signs([1,1,1],[3,-1,1,-1,3],True))
        self.assertTrue(tr.signs([1,-1,-1],[-1,-1,-1,-1,-1],False))
        # Two adjacent positive-slope charts. Both endpoints have a small bend,
        # but their slopes cross horizontal together at an interior excursion.
        a = ((0,-6,1),(0,4,1))
        b = ((0,-4,1),(0,6,1))
        self.assertFalse(tr.check_edge(a,b,0))
        self.assertTrue(tr.check_edge(a,a,0))

    def test_dual_independent_rational_rows(self):
        p = flat()
        rng = np.random.default_rng(217)
        key = encode(p,p.hi*.08)
        coeffs = []
        for k in range(len(p.edges)):
            ids,G,h = du.hinge_terms(p,k)
            cols = [i for i in ids if i in p.free]
            a = {i:F(float(rng.normal())) for i in cols}
            sig = (1,-1)[k%2]
            box = {i:F(float(p.demand[i])) for i in cols}
            focus = {i:q/4 for i,q in box.items()}
            limit = du.relaxation(p,k,sig,a,box,focus)
            theta = math.radians(p.old_bend[k]+8)
            cot = 1./math.tan(theta)
            for _ in range(15):
                x = {i:F(float(rng.random()))*q for i,q in box.items()}
                tv,m,d = map(float,h(x))
                s = math.sqrt(float(G)+tv*tv)
                v = math.sqrt(s*s*(1+cot*cot)+m*m)-cot*s-sig*d
                self.assertLessEqual(v+float(sum(a[i]*x[i] for i in x)),float(limit)+1e-10)
            coeffs.append(dict(k=k,sig=sig,multiplier=.01,
                               coefficients={str(i):float(v) for i,v in a.items()}))
        res = du.bounds(p,key,coeffs,"1")
        self.assertLessEqual(res['physical_rms_lower_mm'],p.statistics(key)["rms_mm"])
        with self.assertRaises(ValueError):
            du.bounds(p,key,[dict(coeffs[0],multiplier=-.5)],"1")


if __name__=="__main__":
    unittest.main(verbosity=2)
