"""Challenge the continuous-square calculation separately from visual resolution."""
from fractions import Fraction as F
from pathlib import Path
import random
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from patch_check import check, clip_record, projection
from patch_limit import limit, split


def lattice(n=5):
    return ({j*n+i: (F(i), F(j), F(1)) for i in range(n) for j in range(n)},
            {2*index+k: tri for index, p in enumerate(j*n+i for j in range(n-1)
             for i in range(n-1)) for k, tri in enumerate(((p,p+1,p+n), (p+1,p+n+1,p+n)))})


class Patch(unittest.TestCase):
    def test_actual_sources(self):
        info = check()
        self.assertEqual([r["half_width_px"] for r in info["tests"]], [5, 3])
        self.assertEqual([r["covered_faces"] for r in info["tests"]], [6, 5])
        self.assertEqual(info["geometry"]["pair_checks"], 6*7*6943)
        self.assertFalse(info["writes"] or info["trial_authorized"])

    def test_seam_and_assignment(self):
        # The diagonal, some vertices and the main anchor coincide exactly.
        pts, faces = lattice()
        self.assertEqual(limit(pts, faces, (2, 2), 0)["radius"], 2)
        self.assertEqual(limit(pts, faces, (1, 2), 0)["radius"], 1)
        self.assertIsNone(limit(pts, faces, (0, 2), 0))
        self.assertIsNone(limit(pts, faces, (2, 8), 0))
        self.assertIsNone(limit(pts, faces, (2, 2), 1))
        with self.assertRaises(ValueError):
            limit(pts, faces, (2, 2), -1)

    def test_one_interior_zero_missed_by_corners(self):
        pts, faces = lattice()
        pts[18] = (F(3), F(3), F(0))
        # Centre (2,2), four square corners and every exterior edge remain 1.
        at = limit(pts, faces, (2, 2), F(1, 3))
        self.assertEqual(at["reason"], "gap")
        self.assertEqual(at["radius"], F(5, 6))
        self.assertEqual(clip_record(pts, faces, (2, 2), at["radius"], 1)[0], F(1, 3))

    def test_internal_hole(self):
        pts, faces = lattice(7)
        faces = {f: ids for f, ids in faces.items() if set(ids) != {32, 33, 39}}
        r = limit(pts, faces, (3, 3), F(1, 10))
        self.assertEqual(r["reason"], "scope")
        self.assertEqual(r["radius"], 1)
        with self.assertRaises(ValueError):
            clip_record(pts, faces, (3, 3), F(5, 4), 1)

    def test_reversing_sign(self):
        pts, faces = lattice()
        for s in (-1, 1):
            # Gap is s*(2x-1). A sign change through zero also limits the square.
            field = {k:(x,y,s*(2*x-1)) for k,(x,y,_) in pts.items()}
            data = limit(field, faces, (2, 2), F(3, 4))
            self.assertEqual(data["sign"], s)
            self.assertEqual(data["radius"], F(9, 8))

    def test_all_windings(self):
        pts, faces = lattice()
        self.assertEqual(limit(pts,{i:t[::-1] for i,t in faces.items()},(2,2),F(0))["radius"],2)
        for bad in ({**faces, 0:faces[0][::-1]}, {**faces,-1:faces[0]}):
            with self.assertRaises(ValueError):
                limit(pts,bad,(2,2),F(0))
        pts[10] = (0, 2, float("nan"))
        with self.assertRaises(ValueError):
            limit(pts,faces,(2,2),0)

    def test_equal_contour_subdivision(self):
        # Arbitrary rational valleys and peaks. Test against a separate clipping
        # calculation just below, on and above each candidate radius.
        gen = random.Random(813214)
        cases = 0
        for i in range(32):
            pts, faces = lattice()
            pts = {k:(x,y,F(gen.randrange(-5, 6),3)) for k,(x,y,_) in pts.items()}
            pts[12] = (F(2), F(2), F((-1)**i))
            t = F(1,3)
            anchor = (F(2),F(2))
            d = limit(pts,faces,anchor,t)
            e = limit(*split(pts,faces),anchor,t)
            self.assertEqual(d["radius"],e["radius"])
            r = d["radius"]
            if d["reason"] == "gap":
                cases += 1
                self.assertGreater(clip_record(pts,faces,anchor,r*63/64,d["sign"])[0],t)
                self.assertEqual(clip_record(pts,faces,anchor,r,d["sign"])[0],t)
                if r*65/64 <= 2:
                    self.assertLessEqual(clip_record(pts,faces,anchor,r*65/64,d["sign"])[0],t)
        self.assertGreaterEqual(cases,30)

    def test_overlap_even_with_shared_vertices(self):
        points = [(0,0),(4,0),(0,4),(1,1),(5,1),(1,5),(3,0)]
        for face in ((0,1,3), (0,3,4), (3,4,5), (4,5,6), (0,1,2)):
            with self.assertRaises(ValueError):
                projection(points, [(0,1,2),face],{0})
        projection([(0,0),(4,0),(0,4),(4,4)],[(0,1,2),(1,2,3)],{0})


if __name__ == "__main__":
    unittest.main()
