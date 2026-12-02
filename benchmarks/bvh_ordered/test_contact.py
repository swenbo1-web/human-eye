from fractions import Fraction
from functools import partial
from pathlib import Path
import random
import sys
import unittest

from human_eye_plugin import _surface_proximity_032 as checked


class BoundedSliceTests(unittest.TestCase):
    def test_strict_crossings_match_exact_interpolation(self):
        rng = random.Random(5401)
        for bits in (3, 53, 250, 499):
            bound = 1 << bits
            for trial in range(40):
                tri = [tuple(rng.randrange(-bound, bound) for _ in range(3)) for _ in range(3)]
                distances = [rng.randrange(1, bound**3) for _ in range(3)]
                distances[trial % 3] *= -1
                if trial % 2:
                    distances = [-d for d in distances]
                for axis in range(3):
                    endpoints = []
                    for i,j in ((0,1),(1,2),(2,0)):
                        if distances[i] * distances[j] < 0:
                            t = Fraction(distances[i], distances[i]-distances[j])
                            endpoints.append(tri[i][axis] + t*(tri[j][axis]-tri[i][axis]))
                    interval = checked._crossing_axis_interval(tri, distances, axis)
                    self.assertEqual([Fraction(*p) for p in interval], sorted(endpoints))

    def test_touch_overlap_and_coplanar_keep_existing_witness_and_charges(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'bvh_directions_053'))
        from contact import exact_controls
        controls = exact_controls(checked, partial(checked._intersection, bounded_slices=True))
        self.assertEqual(len(controls['explicit_geometry']), 6)
