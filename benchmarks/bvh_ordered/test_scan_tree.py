import unittest
from unittest.mock import patch

from human_eye_plugin import surface_geometry as geometry
from human_eye_plugin.surface_proximity import _ScanTreeCache


class Ledger:
    def __init__(self, stop=None):
        self.events = []
        self.stop = stop

    def consume(self, amount, stage):
        self.events.append((amount, stage))
        if len(self.events) == self.stop:
            raise InterruptedError(stage)

    def checkpoint(self, stage):
        self.consume(None, stage)


def boxes(count, shift=(0,0,0), scale=1, edit=-1):
    rows = []
    for i in range(count):
        p = (i % 5, (i*7) % 31, (i*13) % 17)
        lo = tuple(value*scale + offset for value,offset in zip(p,shift))
        hi = tuple(value + scale*(1+i%3) for value in lo)
        if i == edit:
            hi = (hi[0]+1, hi[1], hi[2])
        rows.append((*lo, *hi, *(a+b for a,b in zip(lo,hi))))
    return rows


class ScanTreeTests(unittest.TestCase):
    def test_exact_tree_charges_and_eligibility_on_translation(self):
        for n in (1,7,8,65,256,257,513):
            with self.subTest(n=n):
                cache = _ScanTreeCache()
                for j,shift in enumerate(((0,0,0), (7, -(1<<120), 35), (0,0,0))):
                    data = boxes(n,shift)
                    old,new = Ledger(),Ledger()
                    expected = geometry._bvh_from_flat_bounds(data, old, leaf_size=2)
                    with patch.object(geometry,'_bvh_from_flat_bounds', wraps=geometry._bvh_from_flat_bounds) as build:
                        self.assertEqual(cache.root(data,new), expected)
                    self.assertEqual(new.events, old.events)
                    self.assertEqual(build.call_count, int(j==0 or not 8<=n<=256))

    def test_edits_order_scale_and_retention(self):
        cache = _ScanTreeCache()
        for data in (boxes(35), boxes(35,edit=17), list(reversed(boxes(35))), boxes(35,scale=2)):
            with patch.object(geometry,'_bvh_from_flat_bounds', wraps=geometry._bvh_from_flat_bounds) as build:
                root = cache.root(data, Ledger())
            self.assertEqual(build.call_count, 1)
            self.assertEqual(root, geometry._bvh_from_flat_bounds(data, Ledger(), leaf_size=2))
        cache = _ScanTreeCache()
        for i in range(11):
            data = boxes(256,edit=i)
            self.assertEqual(cache.root(data,Ledger()), geometry._bvh_from_flat_bounds(data,Ledger(),leaf_size=2))
        self.assertEqual(cache.retained_faces,2048)

    def test_every_early_exit_prefix_matches_and_failed_build_is_not_admitted(self):
        cache = _ScanTreeCache()
        initial, shifted = boxes(35), boxes(35,(3,8,-7))
        expected = Ledger()
        geometry._bvh_from_flat_bounds(shifted, expected, leaf_size=2)
        for stop in range(1,len(expected.events)+1):
            failed = Ledger(stop)
            with self.assertRaises(InterruptedError):
                cache.root(initial, failed)
            self.assertEqual(failed.events, expected.events[:stop])
            self.assertEqual(cache.retained_faces, 0)
        cache.root(initial, Ledger())
        for stop in range(1,len(expected.events)+1):
            cancelled = Ledger(stop)
            with self.assertRaises(InterruptedError):
                cache.root(shifted, cancelled)
            self.assertEqual(cancelled.events, expected.events[:stop])
            self.assertEqual(cache.retained_faces, 35)
