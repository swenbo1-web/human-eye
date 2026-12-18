"""Exact constructive controls. These include extremal instances, not only
small random data. Run with isolated Python, with or without an optimizer installed.
"""
from collections import Counter
from fractions import Fraction as F
from pathlib import Path
import hashlib, json, math, random, sys, unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit_policy as check
import audit_design as static
import readout as r


def call(test,obs,eta,world,mode):
    reads=[]
    def ask(site):
        test.assertIn(site,r.PROBES)
        test.assertNotIn(site,reads)
        reads.append(site)
        return world(site)
    z=r.recover(obs,eta,ask,mode)
    test.assertEqual(z.extra,tuple(reads))
    test.assertLessEqual(len(reads),r.METHODS[mode])
    test.assertEqual(set(z.ranges),set(r.CENTRE))
    for a in r.CENTRE:
        test.assertLessEqual(z.ranges[a][0],world(a))
        test.assertGreaterEqual(z.ranges[a][1],world(a))
    return z


def change(x,p):
    trans,flip=p
    return r.turn(x,trans,flip)


def transform(y,p):
    return change(change(y,(-p[0],1)),(0,p[1]))


def poses():
    return [(i,j)for i in range(4)for j in (1,-1)]


class ExtraTests(unittest.TestCase):
    def test_exact_coefficients(self):
        self.assertEqual(check.audit()['extra_sites'],208)
        rows=static.run(Path(__file__).with_name('bounds.json.gz'))
        self.assertEqual([x['layouts']for x in rows],[52,1326])

    def test_sharp_one_probe(self):
        a=check.document('adversary')
        cases={tuple(v['site']):v for v in a['models']}
        # One and the same public vector at all 208 possible queries.
        unit=math.lcm(a['den'],*(m['denominator']for m in cases.values()))
        first=dict(zip(r.OUTER,[v*(2*unit//a['den'])for v in a['initial']]))
        for pose in poses():
            obs={change(k,pose):v for k,v in first.items()}
            def ambiguous(g):
                g=transform(g,pose)
                entry=cases[g]
                p=entry['numerators']
                return (static.val(p[:16],g)+static.val(p[16:],g))*(unit//entry['denominator'])
            out=r.recover(obs,unit,ambiguous)
            self.assertEqual(len(out.extra),1)
            self.assertEqual(out.reason,'shared_probe')
            self.assertEqual(out.width(),(r.LIMIT+1)*unit*2)
            g=transform(out.extra[0],pose)
            t=tuple(a['target'])
            p=cases[g]
            for sign,coeff in [(1,p['numerators'][:16]),(-1,p['numerators'][16:])]:
                target=static.val(coeff,t)*(2*unit//p['denominator'])+sign*unit
                self.assertEqual(abs(target-out.midpoint(change(t,pose))),(r.LIMIT+1)*unit)

    def test_sharp_fixed_costs(self):
        for n in (4,8):
            spec=r.rules('bounds')[str(n)]
            t=max(spec['upper'],key=lambda v:F(sum(abs(w)for _,w in v['weights']),v['scale']))
            eta=t['den']
            def surface(p):
                return static.val(t['poly'],p)
            first={p:((-surface(p)if p in r.FAULTS[0]else surface(p))
                      if p in (r.FAULTS[0]^r.FAULTS[1])else 0)for p in r.OUTER}
            # A reflected schedule is a different layout. Rotate only.
            for pose in [(k,1)for k in range(4)]:
                visible={change(k,pose):v for k,v in first.items()}
                for sign in (-1,1):
                    def truth(site):
                        p=transform(site,pose)
                        if p in r.PROBES:
                            self.assertLessEqual(abs(surface(p)),eta)
                            return 0
                        return sign*(surface(p)+eta)
                    s=call(self,visible,eta,truth,'fixed'+str(n))
                    self.assertEqual(s.width(),2*(1+F(*spec['worst']))*eta)

    def test_axis_nullspace(self):
        # This pair agrees at all points on the two axes and every common
        # uncorrupted boundary site. It can have arbitrarily large amplitude.
        def q(v):
            x,y=v
            return (x-3)*(x-4)*(y-3)*(y-4)*x*y
        y={p:(-q(p)if p in r.FAULTS[0]else q(p))for p in r.OUTER}
        for pose in poses():
            obs={change(k,pose):v for k,v in y.items()}
            z=[]
            for s in (-1,1):
                ans=call(self,obs,0,lambda p:s*q(transform(p,pose)),'adaptive')
                self.assertEqual(ans.width(),0)
                self.assertEqual(len(ans.extra),1)
                self.assertNotEqual(q(transform(ans.extra[0],pose)),0)
                z.append(ans)
            self.assertEqual(z[0].extra,z[1].extra)
            self.assertNotEqual(z[0].ranges,z[1].ranges)

    def test_without_rounding(self):
        A=100**120
        d=lambda p:A*(12+p[0]**3+p[0]*p[1]**3)
        first={p:d(p)for p in r.OUTER}
        for policy in r.METHODS:
            z=call(self,first,0,d,policy)
            self.assertEqual(z.width(),0)
            if policy=='adaptive':
                self.assertEqual(z.extra,())

    def test_random_bounded_errors(self):
        randomizer=random.Random(452099)
        counts=Counter()
        for side in range(4):
            for j in range(40):
                eta=[0,1,8,13][j%4]
                a=[randomizer.randrange(-9,10)for _ in range(16)]
                h={p:static.val(a,p)+randomizer.randint(-eta,eta)for p in static.square(8)}
                y={p:h[p]for p in r.OUTER}
                for p in sorted(r.FAULTS[side]):
                    y[p]+=randomizer.randint(-1,1)*[0,19,100,20000,10**9][j%5]
                for method in r.METHODS:
                    out=call(self,y,eta,h.__getitem__,method)
                    self.assertIn(side,out.considered)
                    counts[method,out.reason]+=1
        self.assertTrue(counts['adaptive','identities']>0)

    def test_off_contract(self):
        first={p:1 for p in r.OUTER}
        for wrong in ({},dict(first)|{(0,0):0},dict(first)|{(4,4):.1}):
            with self.assertRaises(ValueError):
                r.recover(wrong,1,None)
        with self.assertRaises(ValueError):
            r.recover(first,-1,None)
        with self.assertRaises(ValueError):
            r.recover(first,1,lambda p:None,'fixed8')
        with self.assertRaises(ValueError):
            r.recover(first,1,None,'raw')


if __name__=='__main__':
    unittest.main()
