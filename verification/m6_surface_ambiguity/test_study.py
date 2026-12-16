"""Cross-checks for M6 conditional surface research. No private fixtures."""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import math
import random
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import surface as s
import independent as audit
from decision import offer, scene, OPTIONS
from path_bound import line, rational_path, Prefix
from storage import Grid


def triangle(free=(True, True, True)):
    return s.Chart([[0., 0.], [4., 0.], [1., 4.]], [[0, 1, 2]], free)


class WholeFace(unittest.TestCase):
    def test_hand(self):
        q = np.array([[.4, .4, -.008]])
        ch = triangle((True, True, False))
        self.assertEqual(audit.triangle([F(2, 5), F(2, 5), -F(1, 125)],
                                       [F(1, 5), F(1, 5), F(0)]),
                         (F(1, 255), F(1, 255), F(4, 5929)))
        self.assertFalse(s.solve(ch, q).any())
        b = s.solve(ch, q, direction=1, slack_mm=.002)
        np.testing.assert_allclose(b, [.102, .102, 0.], atol=1e-12)
        self.assertAlmostEqual(s.witness(ch, q, b)[1], .002)
        for i in range(2):
            more = b.copy()
            more[i] += 1e-6
            self.assertGreater(s.witness(ch, q, more)[1], .002)

    def test_zero_and_proportions(self):
        ch = triangle()
        q = np.array([[.12, .06, -.08]])
        np.testing.assert_allclose(s.solve(ch, q), q[0], atol=1e-12)
        # Scale copies agree. One changed corner destroys strict mixed-sign freedom.
        self.assertTrue(s.solve(ch, np.vstack((q, 2*q))).any())
        second = q.copy()
        second[0, 0] = np.nextafter(second[0, 0], 0.)
        self.assertFalse(s.solve(ch, np.vstack((q, second))).any())
        self.assertFalse(s.solve(ch, q, error_mm=.00001).any())
        self.assertTrue(s.solve(ch, [[.1, .1, 0.]]).any())
        self.assertFalse(s.solve(ch, np.vstack((q, -q))).any())

    def test_independent_clips(self):
        rng = np.random.default_rng(171)
        ch = triangle()
        data = rng.integers(-25, 26, (1600, 6))/32.
        data[:150, 0] = 0.
        data[150:300, 3:] = data[150:300, :3]
        for d in data:
            r, b = d[:3], d[3:]
            g, h = s.witness(ch, r[None], b)
            a, u, frac = audit.rational_triangle(r, b)
            self.assertAlmostEqual(g, float(a), places=12)
            self.assertAlmostEqual(h, float(u), places=12)
            self.assertEqual(bool(frac), h > 1e-14)
            self.assertLessEqual(frac, 1)
        np.testing.assert_allclose(s.abs_integral_mean(data[:, :3]),
                                   audit.integral(data[:, :3]), atol=2e-14, rtol=1e-13)

    def test_envelopes_and_mixtures(self):
        rng = np.random.default_rng(334)
        ch = triangle()
        for _ in range(125):
            q = rng.uniform(-.7, .7, (3, 3))
            eps = rng.uniform(0., .01, q.shape)
            step = rng.uniform(-.4, .4, 3)
            g, h = s.witness(ch, s.bounds(ch, q, eps), step)
            values = []
            for a, b in zip(q, eps):
                for sign in product([-1., 1.], repeat=3):
                    values.append(a+b*np.array(sign))
            q2 = np.array(values)
            interp = rng.dirichlet(np.ones(len(q2)), size=8) @ q2
            gg, hh = s.witness(ch, np.vstack([q2, interp]), step)
            self.assertAlmostEqual(g, gg)
            self.assertAlmostEqual(h, hh)

    def test_permutation(self):
        ch = triangle()
        q = np.array([[.82, .45, -.51], [.41, .225, -.255]])
        b = s.solve(ch, q)
        for p in ([1, 2, 0], [2, 0, 1], [0, 1, 2]):
            p = np.array(p)
            alt = s.Chart(ch.xy[p]*1.25+44., [[0, 1, 2]], ch.free[p],
                          peak=ch.peak*1.25, total=ch.total*1.25)
            np.testing.assert_allclose(s.solve(alt, -q[::-1, p]*1.25), -b[p]*1.25, atol=1e-9)

    def test_bad_input(self):
        ch = triangle()
        for q in ([], [1., 2., 3.], [[.2, 1.]], [[0., 1., np.nan]], [[True]*3]):
            with self.assertRaises(ValueError):
                s.solve(ch, q)
        for opts in (dict(slack_mm=-.1), dict(error_mm=-1), dict(direction=True),
                     dict(slack_mm=.002), dict(error_mm=float("inf"))):
            with self.assertRaises(ValueError):
                s.solve(ch, [[.3, .3, .4]], **opts)
        for faces in ([[0, 1, 2], [0, 1, 2]], [[0, 1, 3]], [[0, 2, 1]], [[0, 1, 1]]):
            with self.assertRaises(ValueError):
                s.Chart(ch.xy, faces, ch.free)
        self.assertIsNone(offer(ch, None)["estimate_mm"])
        with self.assertRaises(ValueError):
            offer(ch, np.ones((7, 3)))


class Questions(unittest.TestCase):
    def test_agree(self):
        sc = scene(10581, 5, 13)
        r = offer(sc.chart, sc.family)
        self.assertIsNone(r["question"])
        self.assertFalse(r["allowed_to_edit"])
        self.assertEqual(r["trials"], 0)

    def test_opposites_and_wrong(self):
        ch = triangle()
        q = np.multiply.outer(OPTIONS[:, 1], [.24, .28, .23])
        r = offer(ch, q)
        self.assertEqual(r["question"], "ridge")
        self.assertFalse(r["common"].any())
        self.assertFalse(r["allowed_to_edit"])
        if_correct = r["effects"]["ridge"]["conditional"][1]
        self.assertGreater(if_correct.sum(), 0.)
        self.assertGreater(s.witness(ch, q, if_correct)[1], .1)

    def test_signed_caps_and_path(self):
        for k in range(6):
            sc = scene(3401, k, 13)
            ch = sc.chart
            for r in (sc.family[3:4], sc.family):
                b = s.solve(ch, r)
                s.check_limits(ch, b)
                for h in r:
                    metrics = audit.score(ch.faces, ch.area, h, b)
                    self.assertLess(metrics["harm_mm"], 1e-9)
                    self.assertAlmostEqual(metrics["mae_gain_mm"], np.average(
                        audit.integral(b[ch.faces]), weights=ch.area))
                path = audit.path_check(ch, sc.height, b, np.linspace(0, 1, 34))
                self.assertLessEqual(path["added_deg"], 8.0000001)
                self.assertEqual(path["fixed_moves"], 0)


class Path(unittest.TestCase):
    def test_prefix(self):
        ch = s.Chart([[0, 0], [4, 0], [0, 4], [4, 4]],
                     [[0, 1, 2], [1, 3, 2]], [True]*4)
        z = np.zeros(4)
        # 4 mm along one ray gives a large dihedral. The true limit is
        # 4*tan(8 degrees)/sqrt(2) for a single corner of this square.
        v = np.array([.60, 0., 0., 0.])
        self.assertFalse(Prefix(ch, z, v).accepts(1))
        self.assertFalse(rational_path(ch.xy, ch.faces, z, v)[0])
        b = line(ch, z, v)
        self.assertAlmostEqual(b[0], 4*math.tan(math.radians(8.))/math.sqrt(2.), places=6)
        self.assertTrue(rational_path(ch.xy, ch.faces, z, z+b)[0])
        self.assertFalse(rational_path(ch.xy, ch.faces, z, z+b*1.001)[0])

    def test_random_paths(self):
        rng = np.random.default_rng(31806)
        ch = s.Chart([[0, 0], [2, 0], [0, 2], [2, 2]],
                     [[0, 1, 2], [1, 3, 2]], [True]*4)
        for _ in range(80):
            z = rng.uniform(-.2, .2, 4)
            out = line(ch, z, rng.uniform(-.6, .6, 4))
            self.assertTrue(rational_path(ch.xy, ch.faces, z, z+out)[0])
            proof = audit.path_check(ch, z, out, np.linspace(0, 1, 19))
            self.assertLessEqual(proof["added_deg"], 8.0000001)


class Lattice(unittest.TestCase):
    def test_exact(self):
        g = Grid([4, -8, 4], [(0, 1), (1, 2)], [3, 6, 4])
        self.assertEqual(g.exact(), [3, 6, 3])
        g = Grid([4, -7, 4], [(0, 1), (1, 2)], [3, 6, 4])
        self.assertEqual(g.exact(), [0, 0, 0])
        with self.assertRaises(TimeoutError):
            g.greatest(F(1, 3), stop=0)
        with self.assertRaises(ValueError):
            g.minimum([4, 0, 0])

    def test_exhaustive(self):
        rng = random.Random(7231)
        for i in range(144):
            r = [rng.randrange(1, 10)*rng.choice([-1, 1]) for _ in range(4)]
            sides = [(0, 1), (1, 2), (0, 2), (0, 3), (2, 3)]
            caps = [rng.randrange(5) for _ in range(4)]
            floors = [rng.randrange(x+1) for x in caps]
            ks = (F(1, 4), F(1, 2), F(3, 4)) if i % 2 else ()
            stride = 1 if i % 3 else 2
            domain = Grid(r, sides, caps, stride=stride, knots=ks)
            valid = []
            for a in product(*(range(0, min(c, abs(n))+1, stride) for c, n in zip(caps, r))):
                if any(l > m for l, m in zip(floors, a)):
                    continue
                # Independent finite enumeration of storage possibilities and
                # material edge roots. Include ties-to-even at all knot states.
                peak = F(0)
                for w in (F(1), *ks):
                    m = [round(w*x)*(1 if n > 0 else -1) for x, n in zip(a, r)]
                    for u, v in sides:
                        if r[u]*r[v] < 0:
                            t = F(-r[u], r[v]-r[u])
                            peak = max(peak, abs((1-t)*m[u]+t*m[v]))
                valid.append((peak, a))
            if not valid:
                with self.assertRaises(ValueError):
                    domain.minimum(floors)
            else:
                expected = min(x[0] for x in valid)
                tol, optimum = domain.minimum(floors)
                self.assertEqual(expected, tol)
                self.assertEqual(domain.harm(optimum), tol)
                self.assertEqual(optimum, [max(u) for u in zip(*(a for h, a in valid if h == tol))])


if __name__ == "__main__":
    unittest.main(verbosity=2)
