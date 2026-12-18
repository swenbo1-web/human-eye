"""Analytic signs, representable heights, shared rounding and malformed receipts."""
from pathlib import Path
import sys
from fractions import Fraction as F
import unittest
from itertools import product
from copy import deepcopy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import coherence
from normal_tests import hill
from stroke_tests import flat
from stroke import area, mass_error, encode,evaluate
from surface_error import Tube,TubeLayout,Budget,local_tolerance
from joint_rounding import Cells
from trajectory import dot
from paths import need
from verify_support import rooted
from mixture import normal_ok


def probabilistic(points,n):
    u=[v*n for v in points]
    marks=sorted({F(0),F(1)}|{1-p%1 for p in u})
    out=[]
    for a,b in zip(marks,marks[1:]):
        u0=(a+b)/2
        out.append((b-a,tuple(int(v+u0) for v in u)))
    return out


class Continuity(unittest.TestCase):
    def test_threshold(self):
        # Exhaust all 6 subdivisions of each level, including exact endpoints.
        for n in [1,2,3,4]:
            for v in product([F(q,6*n) for q in range(6*n+1)],repeat=3):
                if (max(v)-min(v))*n>1:
                    continue
                distribution=probabilistic(v,n)
                self.assertEqual(sum(q for q,_ in distribution),1)
                self.assertTrue(all(0<=min(u)<=max(u)<=n and max(u)-min(u)<=1 for _,u in distribution))
                for index,x in enumerate(v):
                    self.assertEqual(sum(p*u[index]for p,u in distribution),n*x)
                    self.assertLessEqual(sum(p*(u[index]-n*x)**2 for p,u in distribution),F(1,4))

    def test_deficit_negative_prices_not_a_proof(self):
        jobs=(hill(.26),hill(.4))
        a=jobs[0]
        v=encode(a,a.hi/5)
        table=Cells(coherence.Atlas(jobs,F(1,16)),v)
        base=dict(k='1/5',prices={})
        r=table.verify(base)
        self.assertFalse(r['verified'])
        f=min(table.rows)
        base['prices']={str(f):[[0]*17 for _ in range(3)]}
        base['prices'][str(f)][1][3]=1
        self.assertRaises(ValueError,table.verify,base)
        base['prices'][str(f)][1][3]=0.0
        self.assertRaises(ValueError,table.verify,base)

    def test_curvature_budget(self):
        # Rational 3-vertex interpolation and true area, independently reconstructed.
        a,b=hill(.12),hill(.4)
        b.target[[6,7,13],2]=np.float32(.000126)
        n=4
        key=encode(a,a.hi/4)
        table=Cells(coherence.Atlas((a,b),F(1,n)),key)
        k=F(7,100)
        tau=F(21,1000)
        from joint_rounding import curvature
        def area(points,h):
            u,v,w=[(p[0],p[1],p[2]+z)for p,z in zip(points,h)]
            z=[y-x for x,y in zip(u,v)]
            y=[y-x for x,y in zip(u,w)]
            return rooted((dot(z,z)*dot(y,y)-dot(z,y)**2)/4)
        def ms(x):
            return sum((x[i]+x[(i+1)%3])**2 for i in range(3))/12
        rng=np.random.default_rng(31415)
        paid=0
        for f,(z,p,lo,hi,x,grid) in table.rows.items():
            bound=F(sum(curvature(z,p,lo,hi,x,n,tau/k)),10**15)
            if not bound:
                continue
            def energy(t):
                h=[d+(s-d)*e for d,s,e in zip(lo,hi,t)]
                g=ms(h)-(1+tau/k)*ms([r-w for r,w in zip(h,x)])-tau*(tau+k)
                return sorted(y*g for y in area(z,h))
            for _ in range(30):
                start=int(rng.integers(0,3*n+1))
                v=[F(start+int(rng.integers(0,4)),3*n)for _ in range(3)]
                expected=sum(prob*energy([F(s,n)for s in state])[1]for prob,state in probabilistic(v,n))
                self.assertLessEqual(expected-energy(v)[0],bound)
                paid+=1
        self.assertGreater(paid,50)


class Confidence(unittest.TestCase):
    def test_radius_and_taylor(self):
        for s in (-1,1):
            a=hill(.11,s)
            jobs=a,hill(.19,s)
            key=encode(a,np.array([.01]))
            tol=local_tolerance(jobs,key)
            lo,hi=map(F,[tol["normals_through"],tol['first_known_violation']])
            self.assertLess(hi-lo,F(1,10**11))
            self.assertTrue(Tube(jobs,lo,'independent').check(key)['feasible_normals'])
            self.assertFalse(Tube(jobs,hi,'independent').check(key)['feasible_normals'])
            dz=float(a.demand[12]-a.demand[11])
            h=float(a.motion(key)[12])
            l=float(a.mm[12,0]-a.mm[7,0])
            self.assertAlmostEqual(float(lo),.5*(dz-h/(np.sqrt(1+(h/l)**2)+1)),places=11)

    def test_independent_changes_relative_slopes(self):
        for sign in [-1,1]:
            a=hill(.11,sign)
            b=hill(.16,sign)
            y=encode(a,np.array([.01]))
            bias=Tube((a,b),F(1,125),'bias')
            box=Tube((a,b),F(1,125),'independent')
            self.assertTrue(bias.check(y)['feasible_normals'])
            self.assertFalse(box.check(y)['feasible_normals'])
            self.assertEqual(TubeLayout(bias).eligible,{12})
            self.assertFalse(TubeLayout(box).eligible)
            self.assertTrue(box.parallel)
            self.assertRaises(ValueError,Tube,(a,b),F(0),'bias')
            self.assertRaises(ValueError,Tube,(a,b),F(1,125),'random')
            z=encode(a,a.hi)
            self.assertFalse(bias.check(z)['monotone'])

    def test_tube_unique_sides_and_counterexamples(self):
        a=flat(-1)
        b=flat(-1)
        b.target[40,2]=np.float32(-.000391)
        m=Tube((a,b),F(1,125),'independent')
        v=encode(a,.89*a.hi)
        failures=m.violations(v)
        self.assertGreater(len(failures),0)
        for f,code in failures[:12]:
            s,bits=m.choices[code]
            j=m.jobs[s]
            tri=j.tri[f]
            ideal=j.goal.copy()
            ideal[:,2]=j.target[:,2]*1000
            ideal[tri,2]+=(np.array(bits)*2-1)*.008*a.sign
            actual=a.mm.copy()
            actual[:,2]=evaluate(a.xyz[:,2],v)*1000.
            def N(shape):
                p,q,r=shape[tri]
                n=np.cross(q-p,r-p)
                return n/np.linalg.norm(n)
            self.assertLess(N(ideal)@(N(actual)-N(a.mm)),1.e-14)
        self.assertTrue(Tube((a,b),F(1,125),'bias').check(a.xyz[:,2].astype('<f4'))['feasible_normals'])

    def test_sufficient_energy_bound_with_negative_fixed_errors(self):
        a=flat()
        key=encode(a,.53*a.hi)
        x=a.motion(key)
        rng=np.random.default_rng(305)
        for mode in ['independent','bias']:
            c=Budget(Tube((a,a),F(1,125),mode),0)
            trial=dict(k='1/10')
            proof=c.verify_energy(key,trial)
            self.assertTrue(proof['verified'])
            for _ in range(250):
                dz=.008*rng.uniform(-1,1,1 if mode=='bias' else a.n)
                goal=a.goal.copy()
                goal[:,2]+=dz
                d=goal[:,2]-a.mm[:,2]
                ar=area(goal,a.patch)
                prior=mass_error(d,a.patch,ar)
                post=mass_error(d-x,a.patch,ar)
                value=np.sum(ar)*(prior**2-(1.+.021/.1)*post**2-.021*(.021+.1))
                self.assertGreaterEqual(value,proof['margin_mm4']-1.e-13)
                self.assertGreater(prior-post,.021)
        trial['compensation']={str(a.support[0]):[0,0,1]}
        # The bias method does not consume or need prices. The box reader must reject an unbalanced one.
        self.assertRaises(ValueError,Budget(Tube((a,a),F(1,125),'independent'),0).verify_energy,key,trial)


if __name__=='__main__':
    unittest.main()
