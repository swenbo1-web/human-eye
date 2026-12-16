"""Independent checks on quantized estimates, analytic bands and breakpoints."""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import math
import random
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from integer_surface import GridCheck, benefit, exposed, upper_octagon, ANG
from slider import Interval, upper_quadratic
from independent import integral, rational_triangle
import breakpoints as ev


class IntegerStudy(unittest.TestCase):
    def test_gain_and_gap(self):
        rng = np.random.default_rng(381)
        for _ in range(900):
            h = rng.integers(0, 33, 3).tolist()
            v = rng.integers(-27, 41, 3).tolist()
            g = integral(np.array([v], float))-integral(np.array([v], float)-h)
            self.assertAlmostEqual(benefit(h, v)/3, float(g[0]), places=12)
            gap = rational_triangle(v, h)[0]
            self.assertFalse(exposed(h, v, gap))
            if gap:
                self.assertTrue(exposed(h, v, gap/2))

    def test_round_up(self):
        for i, j in product(range(-30, 31), repeat=2):
            # Angular check is deliberately conservative.
            x = upper_octagon(i, j, 193)
            self.assertGreaterEqual(x/1e15+1e-15, math.hypot(i, j)/193)
        self.assertLess(ANG/1e15, math.radians(8))

    def test_small_grid(self):
        # Two separate signs are admissible on disconnected patches.
        xy = [[0, 0], [8, 0], [0, 8], [9, 0], [17, 0], [9, 8]]
        r = [.25]*3+[-.25]*3
        grid = GridCheck(xy, [[0, 1, 2], [3, 4, 5]], [True]*6, [r])
        self.assertEqual(grid.check(r, [True]), ["strict"])
        b = [.125]*3+[-.125]*3
        self.assertEqual(grid.check(b, [True]), [])
        b[1] *= -1
        self.assertEqual(grid.check(b, [True]), ["mixed_signs"])
        with self.assertRaises(ValueError):
            GridCheck(xy, [[0, 2, 1], [3, 4, 5]], [True]*6, [r])

    def test_endpoint_check(self):
        grid = GridCheck([[0, 0], [4, 0], [0, 4]], [[0, 1, 2]], [True]*3,
                         [[.25]*3, [.1]*3])
        yes, no = [True, False], [True, True]
        self.assertEqual(grid.check([.05]*3, no), [])
        self.assertEqual(grid.check([.1]*3, yes, [.05]*3), [])
        self.assertIn("wrong_peak", grid.check([.11]*3, yes, [.05]*3))
        self.assertIn("wrong_rms", grid.check([.20]*3, yes, [.05]*3))
        self.assertIn("wrong_mean", grid.check([.20]*3, yes, [.05]*3))
        with self.assertRaises(ValueError):
            Interval(grid, [.1875]*3, [.10]*3, [.05]*3, yes)

    def test_interpolation(self):
        grid = GridCheck([[0, 0], [8, 0], [0, 8]], [[0, 1, 2]], [True]*3,
                         [[.25]*3, [.1]*3])
        c = [1000.*2000/ev.UNITS]*3
        b = [1000.*4000/ev.UNITS]*3
        test = Interval(grid, [.1875]*3, b, c, [True, False])
        self.assertTrue(test.proves(F(1, 4), F(1)))
        self.assertFalse(test.proves(F(0), F(1)))
        self.assertTrue(ev.complete(grid, [.1875]*3, b, c, [True, False])["covers_all"])
        self.assertGreater(upper_quadratic(-4, 4, 0, F(0), F(1)), 0)
        self.assertEqual(upper_quadratic(-4, 4, 0, F(0), F(1)), 1)


class WeightCodes(unittest.TestCase):
    def test_exhaust_every_step(self):
        rng = random.Random(312)
        for fused in [False, True]:
            for i in range(5000):
                base = rng.randint((1 << 23)+40266, (1 << 24)-40266)
                distance = rng.randint(1, 40265)
                j = rng.choice([0, distance-1, rng.randrange(distance)])
                a = ev.transition(base, distance, j, fused)
                for direction in (1, -1):
                    delta = direction*distance
                    for w, value in [(a, j+1), (a-1, j)]:
                        # Independent evaluation with either array float32
                        # operations or exact rounding of one affine sum.
                        if fused:
                            v = round(F(ev.weight(w))*delta+base)
                        else:
                            v = int(np.float32(base)+np.float32(ev.weight(w))*np.float32(delta))
                        self.assertEqual(v-base, value*direction)
                        self.assertEqual(ev.ticks_at(base, delta, w, fused), value*direction)

    def test_partition(self):
        for fused in [False, True]:
            for origin in (11394002, 11394003):
                for distance in (1, -3, 7, -9, 45):
                    seq = [[(origin, distance)]]
                    rows = ev.events(0, ev.ONE, seq, [0], fused)
                    self.assertEqual(len(rows), abs(distance)+1)
                    self.assertEqual(sum(b-a+1 for a, b in rows), ev.ONE+1)
                    for j, (a, b) in enumerate(rows):
                        self.assertTrue(0 <= a <= b <= ev.ONE)
                        for k in (a, (a+b)//2, b):
                            self.assertEqual(ev.ticks_at(origin, distance, k, fused),
                                             math.copysign(j, distance))


if __name__ == "__main__":
    unittest.main()
