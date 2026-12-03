"""Differential checks for the bounded first contact used by the R3 nearest solver."""
import itertools
import random
import unittest
from unittest.mock import patch

from human_eye_plugin import surface_proximity as s


class Ticks:
    def __init__(self):
        self.events = []

    def tick(self, stage, amount=1):
        self.events.append((stage, amount))


class FirstContactTests(unittest.TestCase):
    def compare(self, a, b):
        na, nb = s._normal(a), s._normal(b)
        self.assertTrue(any(na) and any(nb))
        old, new = Ticks(), Ticks()
        full, da, db = s._intersection_with_planes(a, b, na, nb, old)
        found, ha, hb = s._intersection_with_planes(a, b, na, nb, new, fast_ints=True, first_only=True)
        self.assertEqual((found[:1], ha, hb, new.events), (full[:1], da, db, old.events))
        return bool(found)

    def test_touches_ties_disjoint_coplanar_and_vertex_order(self):
        flat = ((0,0,0),(12,0,0),(0,12,0))
        others = [((1,1,-3),(1,1,5),(1,8,2)), ((6,6,0),(8,6,-3),(6,9,3)),
                  ((0,0,0),(12,0,0),(6,0,7)), ((0,0,0),(-5,2,3),(2,-5,4)),
                  ((5,1,0),(15,1,0),(2,6,0)), ((20,20,-1),(20,20,1),(20,23,4))]
        for tri in others:
            for a in itertools.permutations(flat):
                for b in itertools.permutations(tri):
                    self.compare(a,b)
                    self.compare(b,a)

    def test_random_scale_and_large_translation(self):
        rng = random.Random(6001)
        contacts = misses = 0
        for bits in (6, 54, 161, 497):
            for _ in range(80):
                pts = [tuple(rng.randrange(-(1 << bits), 1 << bits) for _ in range(3)) for _ in range(6)]
                if self.compare(pts[:3],pts[3:]):
                    contacts += 1
                else:
                    misses += 1
            offset = (1 << bits) - 16
            move = lambda t: [tuple(x+offset for x in vertex) for vertex in t]
            self.compare(move(((0,0,0),(8,0,0),(0,8,0))), move(((2,1,-1),(2,1,4),(2,9,3))))
        self.assertGreater(contacts, 35)
        self.assertGreater(misses, 100)

    def test_unbounded_route_keeps_checked_slice(self):
        a = ((0,0,0),(8,0,0),(0,8,0))
        b = ((2,1,-1),(2,1,4),(2,9,3))
        with patch.object(s, '_first_bounded_contact', side_effect=AssertionError('wide route')):
            result, _, _ = s._intersection_with_planes(a,b,s._normal(a),s._normal(b),Ticks(),first_only=True)
        self.assertTrue(result)
