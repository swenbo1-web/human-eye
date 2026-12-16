"""Tests of the local obstruction and wrong-answer bounds, on small new examples."""
from fractions import Fraction as F
from itertools import product
import math
from pathlib import Path
import random
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conditional as c
import secant
import squared
import answer_risk
from decision import scene, offer, area_mean, OPTIONS, QUESTIONS, EPS
from independent import integral, losses
from surface import solve, signed_rays, witness, Chart, bounds


class GeometricFloor(unittest.TestCase):
    def test_simple_plane(self):
        # Plane z=x with a zero trace through the y-axis. A can attain the
        # full target at its free vertices, but then moves the intersection.
        g = dict(faces=[[0, 1, 2]], footprint_count=1, free=[1, 2],
                 xyzr=[[-1, 0, 0, -1], [1, -1, 0, 1], [1, 1, 0, 1]])
        result = secant.analyze(g, F(1))
        self.assertAlmostEqual(result["signed_floor_deg"], 45.)
        self.assertAlmostEqual(result["positive_only_floor_deg"], 45.)
        self.assertEqual(result["peak_witness"]["secant_mm"], [1., 0., 0.])
        self.assertAlmostEqual(result["tradeoff_floor_mm"], .5, places=8)
        self.assertTrue(result["incompatible"])
        self.assertFalse(secant.analyze(g, 0)["incompatible"])
        g["xyzr"][0][3] = 0
        self.assertFalse(secant.analyze(g, 1)["incompatible"])

    def test_interval(self):
        # Check the minimum of each quadratic against endpoints and any extremum.
        rng = random.Random(3131)
        for _ in range(1500):
            a, b, value, t = [F(rng.randint(-27, 27), 13) for _ in range(4)]
            t = abs(t)
            obs = [-t, t]
            if a and abs(b/a) < t:
                obs.append(-b/a)
            expect = min(a*v*v+2*b*v+value for v in obs) > 0
            self.assertEqual(secant.excludes((a, b, value), t), expect)
            if value <= 0 or a > 0 and b*b-a*value < 0 or a == b == 0:
                continue
            m = secant.floor_delta((a, b, value))
            self.assertTrue(secant.excludes((a, b, value), m))
            self.assertFalse(secant.excludes((a, b, value), m+F(1, 10**10)))

    def test_pinned_example(self):
        a = secant.development()
        self.assertEqual(a["conflicting_parents"], 27)
        self.assertEqual(a["tradeoff_floor_mm"], .0030412166)
        self.assertGreater(a["signed_floor_deg"], a["baseline_deg"]+3.2)
        self.assertTrue(a["incompatible_with_numeric_margin"])

    def test_zero_data(self):
        g = dict(faces=[[0, 1, 2]], footprint_count=1, free=[],
                 xyzr=[[0, 0, 0, 0], [1, 0, 0, 0], [0, 1, 0, 0]])
        self.assertFalse(secant.analyze(g, F(1, 2))["incompatible"])
        g["faces"][0].reverse()
        with self.assertRaises(ValueError):
            secant.analyze(g, F(1, 2))


class AmbiguousAnswers(unittest.TestCase):
    def setUp(self):
        self.chart = Chart([[0, 0], [6, 0], [0, 5]], [[0, 1, 2]], [True]*3)
        self.family = np.array([[.04, .04, .04], [.02, .02, .02]])
        self.subset = np.array([True, False])

    def test_moments(self):
        rng = np.random.default_rng(1639)
        a, b = (rng.integers(-4, 5, (1000, 3))*.125 for _ in range(2))
        g = c.moment(a)
        np.testing.assert_allclose((g*a).sum(axis=1), integral(a), atol=2e-14)
        self.assertLessEqual(float(np.max((g*b).sum(axis=1)-integral(b))), 2e-14)

    def test_signed_portions(self):
        # With a mixed answer, the worst-error vertex can be a different one
        # on each side. The pointwise relaxation must never overstate gain.
        ch = self.chart
        x = np.array([[.17, -.07, .04]])
        ray = signed_rays(ch, x)
        wrong = np.array([[.02, -.04, .01], [-.05, .01, .0]])
        obj = c.Alternative(ch, ray, wrong, .003)
        self.assertAlmostEqual(obj.weight.sum(), 1.)
        for w in (0., .17, .5, .8, 1.):
            b = w*ray.extreme
            g = obj.gain(b)
            np.testing.assert_allclose(g, obj.gain(b, check=True), atol=1e-14)
            for i, q in enumerate(wrong):
                for e in product((-.003, 0., .003), repeat=3):
                    r = (q+e)[None]
                    actual = (integral(r)-integral(r-b))[0]
                    self.assertLessEqual(g[i], actual+1e-13)
                for k in (0., .18, .73, 1.):
                    other = k*ray.extreme
                    self.assertLessEqual(obj.gain(other)[i],
                                         g[i]+obj.plane(b, i)@(other-b)+1e-13)

    def test_pareto(self):
        # The smaller goal is attained exactly by the common solution.
        # No adjustment can improve its mean error below zero.
        ch, q, sel = self.chart, self.family, self.subset
        common = solve(ch, q)
        for rule, optimum in [("none", .028), ("current", .028), ("consensus", .020)]:
            b, info = c.conditional(ch, q, sel, error=0., limit=.008, common=common, floor=rule)
            self.assertAlmostEqual(area_mean(ch, b), optimum, places=9)
            self.assertAlmostEqual(info["worst_gain"], .04-optimum, places=9)
        no = np.vstack([q[0], -q[1]])
        b, info = c.conditional(ch, no, sel, error=.001, limit=.008, common=np.zeros(3))
        np.testing.assert_allclose(b, 0., atol=1e-12)

    def test_outside_guard(self):
        ch, q, sel = self.chart, self.family, self.subset
        unsafe = solve(ch, q[:1])
        common = solve(ch, q)
        for e in (-1., True, None, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                c.conditional(ch, q, sel, error=0., limit=e, common=common)
            with self.assertRaises(ValueError):
                answer_risk.restrict(ch, q, q[:1], e)
        for s in (sel.astype(int), [False, False], [True, True], None):
            with self.assertRaises(ValueError):
                c.conditional(ch, q, s, error=0., limit=0., common=common)
        with self.assertRaises(ValueError):
            c.conditional(ch, q, sel, error=0., limit=.008, common=unsafe)
        with self.assertRaises(ValueError):
            answer_risk.restrict(ch, q, -q[:1], 0.)
        with self.assertRaises(ValueError):
            answer_risk.line(ch, q, unsafe, common, .008)
        # A pointwise bound cannot cover a missing target.
        self.assertGreater(witness(ch, -q[:1], common)[1], .019)

    def test_mass_worst_by_enumeration(self):
        # Use brute-force combinations of the vertex uncertainty bounds.
        ch = self.chart
        rng = np.random.default_rng(2601)
        for _ in range(160):
            a, b, r0, r1 = rng.integers(-12, 13, (4, 3))/64
            r = np.array([r0, r1])
            e = 1/128.
            q, v, den, t = squared.integer_line(ch, r, a, b, error=e)
            self.assertGreater(den, 0)
            self.assertLessEqual(t*(t*q+v), 0)
            if q and t < 1:
                beyond = t+F(1, 10**14)
                self.assertGreater(beyond*(beyond*q+v), 0)
            expected = max(np.mean([(x[i]+x[j])**2-(y[i]+y[j])**2
                                    for i, j in ((0, 1), (1, 2), (2, 0))])*.25
                           for f in r for delta in product((-e, e), repeat=3)
                           for x, y in [(f+delta-b, f+delta-a)])
            self.assertAlmostEqual((q+v)/den, expected, places=13)
            co = squared.coefficients(ch, r, a, b-a, e)
            np.testing.assert_allclose(co, [q/den, v/den], atol=1e-14)

    def test_endpoint_error_is_not_the_worst_vertex_error(self):
        ch = self.chart
        a = np.zeros(3)
        b = np.array([.02, -.02, 0.])
        r = np.array([[.02, -.02, 0.]])
        e = .02
        # Simultaneously raising/lowering all vertices misses the adverse signs.
        both = [np.dot(b, squared.mass(ch, b-2*(r[0]+v))) for v in (-e, e)]
        self.assertLess(max(both), 0.)
        q, v, den, t = squared.integer_line(ch, r, a, b, error=e)
        self.assertGreater((q+v)/den, 0.)
        self.assertEqual(t, 0.)

    def test_both_losses(self):
        sc = scene(9751, 2, 13)
        ch, r = sc.chart, sc.family
        d = offer(ch, r)
        sel = OPTIONS[:, QUESTIONS.index(d["question"])] > 0
        common = d["common"]
        b, trace = squared.dual_guard(ch, r, sel, error=EPS, limit=.008, common=common)
        self.assertGreater(trace["rms_cuts"], 0)
        self.assertGreater(area_mean(ch, b)-area_mean(ch, common), .00048)
        q, v, den, t = squared.integer_line(ch, r, common, b, error=EPS)
        self.assertEqual(t, 1)
        self.assertLess((q+v)/den, 0.)
        with self.assertRaises(ValueError):
            squared.dual_guard(ch, r, sel, error=EPS, limit=None, common=common)

    def test_tiling_sensitivity(self):
        sc = scene(9751, 2, 13)
        ch, r = sc.chart, sc.family
        d = offer(ch, r)
        sel = OPTIONS[:, QUESTIONS.index(d["question"])] > 0
        common = d["common"]
        with self.assertRaises(ArithmeticError):
            c.conditional(ch, r, sel, error=EPS, limit=.008, common=common, rounds=1)
        y, out = c.conditional(ch, r, sel, error=EPS, limit=.008, common=common)
        self.assertLess(out["rounds"], 30)
        self.assertGreater(out["cuts"], 1)
        self.assertGreater(area_mean(ch, y)-area_mean(ch, common), .00048)
        for q in bounds(ch, r, EPS):
            gain = float(np.average(integral(q[ch.faces])-integral((q-y)[ch.faces]), weights=ch.area))
            self.assertGreaterEqual(gain+1e-9, area_mean(ch, common))
        for m in (0., .002, .008, .021):
            all_q, selected_q = bounds(ch, r, EPS), bounds(ch, r[sel], EPS)
            h = answer_risk.restrict(ch, all_q, selected_q, m)
            self.assertLessEqual(max(witness(ch, selected_q, h)), 1e-9)
            self.assertLessEqual(max(witness(ch, all_q, h)), m+1e-9)
            self.assertLessEqual(max(losses(ch.faces, ch.area, q, h)["outside_mm"] for q in all_q),
                                 m+1e-9)


if __name__ == "__main__":
    unittest.main()
