"""Unit, metamorphic and exact adversarial checks. No workspace or Blender needed."""
from fractions import Fraction as F
from pathlib import Path
import sys
import random
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from chart import Chart
from windows import Windows, choose, TICKS, BAD
from box_audit import Oracle, verdict, extrema, crop, area2, touches, square


def graph(height,axis=(0,2,5),rows=None):
    rows = axis if rows is None else rows
    m = len(axis)
    v,f = {},{}
    for j,y in enumerate(rows):
        for i,x in enumerate(axis):
            k = i+j*m
            v[k] = (x,y,*height(x,y))
            if i and j:
                f[len(f)] = (k-m-1,k-m,k-1)
                f[len(f)] = (k-m,k,k-1)
    return v,f


def interior(seed):
    rng = random.Random(seed)
    xs,ys = (tuple(sorted(rng.sample(range(-13,24),4))) for _ in range(2))
    xy = [tuple(F(v,6) for v in grid) for grid in (xs,ys)]
    val = lambda: F(rng.randrange(-60,75),1000)
    return Chart(*graph(lambda x,y:(val(),val()),*xy))


class Challenges(unittest.TestCase):
    def test_parallel_slopes(self):
        # Same material always separates; independently moved wells need not.
        mesh = Chart(*graph(lambda x,y:(F(x,10)+F(1,20),F(x,10)),(0,5)))
        p = mesh.at(0,[F(1,4),F(3,8),F(3,8)])
        q = extrema(mesh,p,F(1))
        self.assertEqual(q["common"],F(1,20))
        self.assertEqual(q["independent"],F(-3,20))
        self.assertFalse(verdict(q,"independent",mesh.tau))
        self.assertTrue(verdict(q,"common",mesh.tau))

    def test_lattice_hidden_spike(self):
        # A trough entirely between raster centres defeats point sampling even at 1/2 px.
        x = (0,F(10000,100000),F(10001,100000),F(10002,100000),3)
        mesh = Chart(*graph(lambda a,b:(int(a!=x[2]),0),x,(0,3)))
        g = Windows(mesh)
        j,i = 3-g.y0,3-g.x0
        self.assertEqual(g.query(2,"common")[j-2,i-2],TICKS)
        self.assertEqual(g.query(3,"common")[j-3,i-3],BAD)
        self.assertEqual(g.blocks[0][j,-g.x0,4],BAD)
        x = (0,F(61,100),F(611,1000),F(62,100),3)
        mesh = Chart(*graph(lambda a,b:(int(a!=x[2]),0),x,(0,3)))
        g = Windows(mesh)
        j,i = 3-g.y0,3-g.x0
        self.assertEqual(g.query(2,"common")[j-2,i-2],0)

    def test_boundary(self):
        m = Chart(*graph(lambda x,y:(1,0),(0,4)))
        g = Windows(m)
        j,i = 4-g.y0,4-g.x0
        self.assertEqual(g.query(4,"common")[j-4,i-4], BAD)
        self.assertEqual(g.query(3,"independent")[j-3,i-3], TICKS)
        self.assertEqual(touches((0,0),(4,4),square(2,0,1)),(1,1))
        self.assertIsNone(touches((0,0),(4,4),square(3,0,1)))

    def test_tolerance_ties(self):
        for t,ok in [(F(0),False),(F(1,10**13),True),(F(-1,10**13),False)]:
            mesh = Chart(*graph(lambda x,y:(F(20,1000)+t,F(-1,1000)),(0,3)))
            p = choose(mesh)["centres"]["B"]["radii"]["independent"]["half_width_px"]
            self.assertEqual(ok,p is not None and p>0)

    def test_orientation_invariance(self):
        m = interior(1250)
        reverse = Chart(m.vertices,{k:list(reversed(t)) for k,t in m.faces.items()})
        a,b = Windows(m),Windows(reverse)
        self.assertEqual(a.events,b.events)
        for x,y in zip(a.blocks,b.blocks):
            np.testing.assert_array_equal(x,y)

    def test_crossed_edge(self):
        v,t = graph(lambda x,y:(1,0),(0,4))
        v[3] = (-1,3,1,0)
        self.assertRaises(ValueError,Chart,v,t)
        v,t = graph(lambda x,y:(1,0),(0,4))
        t[2] = t[0]
        self.assertRaises(ValueError,Chart,v,t)

    def test_touching_components(self):
        v,t = graph(lambda x,y:(x,y))
        self.assertRaises(ValueError,Chart,{k:v[k] for k in (1,3,4,5,7)},{1:t[1],6:t[6]})

    def test_flipping_label(self):
        m = Chart(*graph(lambda x,y:(F(x,27),F(y,90))))
        swap = Chart({k:(x,y,b,a) for k,(x,y,a,b) in m.vertices.items()},m.faces)
        q,r = choose(m),choose(swap)
        for k,left in q["centres"].items():
            right = r["centres"][k]
            self.assertEqual(left["xy"],right["xy"])
            self.assertEqual(left["difference_mm"],-right["difference_mm"])
            for mode in ("common","independent"):
                self.assertEqual(left["radii"][mode]["half_width_px"],right["radii"][mode]["half_width_px"])

    def test_independent_clipping_on_every_qualifying_node(self):
        checked = 0
        for seed in range(256):
            mesh = interior(seed)
            g = Windows(mesh)
            a = mesh.peak()
            o = Oracle(mesh)
            rng = g.candidates(a)
            for kind in ("independent","common"):
                best = []
                for j,i in g.nodes:
                    if not rng[j,i]:
                        continue
                    p = g.spot((j,i))
                    for r in range(1,min(g.shape)//2+1):
                        if min(i,j)<r or j+r>g.shape[0] or i+r>g.shape[1]:
                            break
                        val = o.at(p,r)
                        z = int(g.query(r,kind)[j-r,i-r])
                        if not val["inside"]:
                            self.assertLess(z,BAD//2)
                            break
                        v = val[kind]*TICKS
                        if v>0:
                            self.assertTrue(z <= v < z+(1 if kind=="common" else 2))
                        if not verdict(val,kind,mesh.tau):
                            break
                        checked += 1
                    best.append(p)
                result = g.optimize(kind,a,o,rng)
                if abs(a.gap)>mesh.tau:
                    def rank(s):
                        n = o.max_radius(s,kind)
                        return n,o.at(s,n)[kind],abs(s.gap),-s.data[1],-s.data[0],-s.face
                    credit = max(best+[a],key=rank)
                    self.assertEqual(result[0],credit)
                    self.assertEqual(result[1],rank(credit)[0])
                    self.assertLess(result[1]/2,result[2])
                else:
                    self.assertEqual(result[1],-1)
        self.assertGreater(checked,100)
        print("positive independent or same-position windows",checked)


if __name__=="__main__":
    unittest.main(verbosity=2)
