"""Small independently enumerable cases for normal cones and lower bounds."""
from pathlib import Path
import sys
import unittest
from fractions import Fraction as F
import math
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from stroke import Problem,area,normals,evaluate,encode,angle
from trajectory import chord_vectors,dot
from face_progress import progress,slopes
import frontier
import normal_bound as nb
from normal_barrier import propagate


def hill(mid,sign=1):
    v = np.array([(i-2,j-2,0) for i in range(5) for j in range(5)],dtype=float)
    xyz = (v*1.e-3).astype('f').astype('d')
    target = xyz.copy()
    mask = abs(v).max(axis=1)<1.5
    target[mask,2] = sign*np.float32(.00010)
    target[12,2] = sign*np.float32(.001*mid)
    tri = []
    for i in range(4):
        for j in range(4):
            n = 5*i+j
            tri.extend(((n,n+5,n+6),(n,n+6,n+1)))
    t = np.array(tri,dtype='i')
    return Problem(xyz,target,t,np.flatnonzero(mask),np.flatnonzero(mask[t].any(axis=1)),sign)


class Checks(unittest.TestCase):
    def test_locked_predicate(self):
        for mid in (.05,.1,.15,.25):
            for sign in (1,-1):
                p = hill(mid,sign)
                self.assertEqual(p.free.tolist(),[12])
                before = p.xyz[:,2].astype("f")
                frozen = propagate(p,before)
                self.assertEqual(frozen["forced"],int(mid<=.1))
                a = .001*1000*abs(p.goal[12,2]-p.goal[11,2])
                for w in range(70):
                    y = encode(p,p.hi*w/69.)
                    x = p.motion(y)[12]
                    score = progress(p,before,y)
                    expected = (not x) or (mid>.1 and x<=2*a)
                    self.assertEqual(score["worse"]==0,expected)
                    self.assertEqual(score["equal"]+score["worse"]+score["closer"],len(p.patch))
                if mid<=.1:
                    result = nb.exact(p,before,before,[])
                    self.assertLessEqual(result['max_gain_mm'],2.e-12)

    def test_planes_and_margins(self):
        rng = np.random.default_rng(73)
        # Check arbitrary separator choices against dense direction samples in the allowed cone.
        for k in range(500):
            norm = lambda u:u/np.linalg.norm(u)
            goal = np.r_[rng.normal(0,.25,2),1.]
            cur = np.r_[rng.normal(0,.25,2),1.]
            t,n = norm(goal),norm(cur)
            if t@n<.5:
                continue
            w = rng.normal(size=3)*10.
            slack = int(rng.integers(257))/32.
            exact = lambda a:tuple(F(float(v)) for v in a)
            plane = nb.support(exact(cur),exact(goal),exact(w),slack)
            self.assertLessEqual(dot(plane,exact(cur)),F(0))
            angle0 = math.acos(t@n)+math.radians(slack)
            # Maximise the support over each latitude circle analytically.
            row = np.array(plane,float)
            at = float(t@row)
            lhs = max(at*math.cos(x)+np.linalg.norm(row-t*at)*math.sin(x)
                  for x in np.linspace(0.,angle0,25))
            self.assertLess(lhs,2.e-10)

    def test_angular_at_integer_cut(self):
        rng = np.random.default_rng(618)
        for kind in (1,-1):
            p = hill(.21,kind)
            before = p.xyz[:,2].astype("f")
            for _ in range(240):
                x = encode(p,p.hi*rng.uniform())
                want = int(rng.integers(257))/32.
                res = frontier.assess_normals(p,before,x,want)
                q = p.mm.copy()
                q[:,2] = 1.e3*evaluate(p.xyz[:,2],x)
                v = normals(p.goal,p.patch)
                loss = angle(normals(q,p.patch),v)-angle(normals(p.mm,p.patch),v)
                self.assertEqual(res["ok"],loss.max()<=want)
                self.assertLess(abs(max(0.,loss.max())-res['peak_increase_deg']),1.e-9)

    def test_lower_with_untrusted_prices(self):
        for sign in (1,-1):
            p = hill(.15,sign)
            start = p.xyz[:,2].astype("f")
            target = encode(p,p.hi*.51)
            f = int(p.actual_faces[0])
            rows = [dict(face=f,w=[.9,1.,.1],price=.1),dict(face=f,w=[0.,0.,1.],price=.03)]
            for slack in [0.,.0625,2.0,8.0]:
                bound = nb.exact(p,start,target,rows,slack)
                n,t = p.mm.copy(),p.goal
                ref = normals(t,p.patch)
                init = angle(normals(n,p.patch),ref)
                for w in range(150):
                    trial = encode(p,p.hi*w/149.)
                    n[:,2] = 1e3*evaluate(p.xyz[:,2],trial)
                    if (angle(normals(n,p.patch),ref)-init).max()<=slack:
                        value = p.statistics(trial)
                        self.assertGreaterEqual(value["rms_mm"]+1e-12,bound["normal_lower_mm"])
                        self.assertLessEqual(value['improved_mm'],bound["max_gain_mm"]+1e-12)
                with self.assertRaises(ValueError):
                    nb.exact(p,start,target,[dict(rows[0],price=-.1)],slack)


if __name__=="__main__":
    unittest.main(verbosity=2)
