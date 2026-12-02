"""Exact tree pruning and ownership of private nearest-capture snapshots."""
from copy import deepcopy
import json
import random
import unittest

from human_eye_plugin import _surface_proximity_032 as reference
from human_eye_plugin import surface_proximity as kernels
from verification.test_m4_capture_001 import capture, m
from verification.test_source_region_display_host import display_fixture


class PruningTest(unittest.TestCase):
    def test_plane_and_box_bounds_match_checked_values_and_checkpoints(self):
        rng = random.Random(520)
        for bits in (3, 53, 250, 499):
            size = 1 << bits
            for trial in range(32):
                points = [tuple(rng.randrange(-size, size) for _ in range(3)) for _ in range(6)]
                if trial % 8 == 0:
                    points[1] = points[2]
                left, right = kernels._build_fast_triangles([(0, 1, 2), (3, 4, 5)], points)
                denominator = rng.randrange(1, size)
                for best in ((0, 1), (rng.randrange(size * size), denominator)):
                    checked_order, fast_order = [], []
                    checked = reference._Work(checked_order.append, {})
                    fast = reference._Work(fast_order.append, {})
                    self.assertEqual(kernels._triangle_plane_bounds(left, right, best, fast, fast_ints=True),
                                     reference._triangle_plane_bounds(left, right, best, checked))
                    self.assertEqual((fast.counts, fast_order), (checked.counts, checked_order))
                    self.assertEqual(kernels._aabb_exceeds_best(left[4], right[4], best, fast_ints=True),
                                     reference._aabb_exceeds_best(left[4], right[4], best))

    def test_exact_plane_tie_and_adjacent_incumbents(self):
        side = (1 << 499) - 1
        points = [(x, y, z) for z in (0, side) for x, y in ((0, 0), (side, 0), (0, side))]
        left, right = kernels._build_fast_triangles([(0, 1, 2), (3, 4, 5)], points)
        for delta in (-1, 0, 1):
            best = (side * side * 3 + delta, 3)
            for plane in (reference._triangle_plane_bounds, kernels._triangle_plane_bounds):
                budget = reference._Work(lambda stage: None, {})
                options = {'fast_ints': True} if plane is kernels._triangle_plane_bounds else {}
                pruned, _ = plane(left, right, best, budget, **options)
                self.assertEqual(pruned, delta == -1)
                self.assertEqual(budget.counts['plane_projection_tests'], 3 if pruned else 6)
            self.assertEqual(kernels._aabb_exceeds_best(left[4], right[4], best, fast_ints=True), delta == -1)


class CaptureTest(unittest.TestCase):
    def setUp(self):
        self.host, self.objects = display_fixture(resident=True)
        self.addCleanup(self.host.close_residency)

    def test_first_and_repeated_results_are_detached_from_each_other_and_the_resource(self):
        first = capture(self.host)
        expected = deepcopy(first)
        def damage(packet):
            packet['capture']['meshes'][0]['vertices'][0][0] += 123
            packet['coverage'][0]['witness']['triangle_world_m'][0][0] -= 456
            packet['capture']['display_snapshot']['objects'].clear()
            packet['binding']['host_identity']['object_instances'].clear()
        damage(first)
        second = capture(self.host)
        self.assertEqual(second, expected)
        damage(second)
        self.assertEqual(capture(self.host), expected)
        self.assertEqual(self.host.residency_work()['nearest_cache_hits'], 2)

    def test_document_budget_on_miss_hit_and_display_refresh(self):
        expected = capture(self.host)
        size = len(json.dumps(expected, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode())
        self.host._residency.nearest.clear()
        with self.assertRaisesRegex(m.BlenderHostError, 'acquisition_document_budget_exceeded'):
            capture(self.host, max_response_bytes=size - 1)
        self.assertFalse(self.host._residency.nearest)
        self.assertEqual(capture(self.host, max_response_bytes=size), expected)
        with self.assertRaisesRegex(m.BlenderHostError, 'acquisition_document_budget_exceeded'):
            capture(self.host, max_response_bytes=size - 1)
        self.objects[0].effective_visible = False
        updated = capture(self.host)
        self.assertNotEqual(updated['capture']['display_snapshot'], expected['capture']['display_snapshot'])
        self.assertEqual(updated['capture']['revision'], expected['capture']['revision'])
        fresh_size = len(json.dumps(updated, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode())
        with self.assertRaisesRegex(m.BlenderHostError, 'acquisition_document_budget_exceeded'):
            capture(self.host, max_response_bytes=fresh_size - 1)
        self.assertEqual(capture(self.host, max_response_bytes=fresh_size), updated)
