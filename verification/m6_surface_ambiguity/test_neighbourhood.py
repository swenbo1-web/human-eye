"""Counterexamples to centre-only and per-axis perturbation checks."""
from fractions import Fraction as F
from itertools import permutations
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from neighbourhood import bounds
from visible_region import check, separated, check_view


class Projection(unittest.TestCase):
    def test_region(self):
        r = check()
        self.assertEqual(r["other_triangles_checked"], 41658)
        self.assertGreater(r["independent_perturbations_min_mm"], .057)
        self.assertLessEqual(r["independent_perturbations_min_mm"],
                             r["same_perturbation_min_mm"])

    def test_common_motion(self):
        p = [(0, 0), (6, 0), (0, 6)]
        for seq in permutations(range(3)):
            v = [p[i] for i in seq]
            z = [x+y for x, y in v]
            r = bounds(v, (1, 1), z, [a+1 for a in z], F(1, 2))
            self.assertEqual(r["shared"], 1)
            self.assertEqual(r["independent"], 0)

    def test_zero_inside(self):
        tri = [(0, 0), (6, 0), (0, 6)]
        r = bounds(tri, (1, 1), [0, 6, 6], [F(9, 4)]*3, F(1, 4))
        self.assertEqual(r["shared"], 0)
        self.assertIsNone(bounds(tri, (1, 1), [0]*3, [1]*3, 1))
        with self.assertRaises(ValueError):
            bounds(tri, (1, 1), [0]*3, [1]*3, -1)
        with self.assertRaises(ValueError):
            bounds([(0, 0)]*3, (1, 1), [0]*3, [1]*3, 0)

    def test_boundary_contact(self):
        box = [(0, 0), (1, 0), (1, 1), (0, 1)]
        self.assertFalse(separated(box, [(1, 1), (2, 1), (1, 2)]))
        self.assertTrue(separated(box, [(1, 2), (2, 2), (2, 1)]))

    def test_hidden_between_corners(self):
        def plane(z):
            return [(F(x, 1000), F(y, 1000), F(z, 1000))
                    for x, y in [(0, 0), (30, 0), (0, 30)]]
        # Nominal point (10,10) and four corners (9/11,9/11) in mm.
        corners = [tuple(F(t, 30) for t in (30-x-y, x, y))
                   for x, y in ((9, 9), (11, 9), (11, 11), (9, 11))]
        faces = [(0, 1, 2)]
        check_view(plane(0), faces, 0, corners, "front")
        for z in (-1, 1):
            # A fully interior overlap, missed by the centre and corner rays.
            # Even a rear overlap refuses this sufficient test.
            tiny = [(F(x, 10000), F(y, 10000), F(z, 1000))
                    for x, y in [(103, 103), (105, 103), (103, 105)]]
            with self.assertRaises(ValueError):
                check_view(plane(0)+tiny, faces+[(3, 4, 5)], 0, corners, "front")


if __name__ == "__main__":
    unittest.main()
