import hashlib
import math
import random
import unittest
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from human_eye_plugin import task_query as tq
from human_eye_plugin import _surface_proximity_032 as legacy, surface_proximity as surface
from human_eye_plugin.runtime_identity import runtime_identity
from human_eye_plugin.scene_cache import SpatialSceneCache


def plane(offset, oblique=True):
    if oblique:
        return [[-3., 3. + offset, 0.], [3., -3. + offset, 0.], [-3., 3. + offset, 1.]]
    return [[offset, 0., 0.], [offset, 1., 0.], [offset, 0., 1.]]


def packet(rows, *, oblique=True):
    items = [dict(object_id=oid, name=oid, mark_label=str(i), vertices=plane(offset, oblique),
                  faces=[[0, 1, 2]] * count) for i, (oid, offset, count) in enumerate(rows)]
    ids = {item['name']: 'instance-' + item['name'] for item in items}
    identity = dict(schema_version='1.0', document_epoch='unit-test', object_instances=ids)
    host_sha = next(r['sha256'] for r in runtime_identity()['source_files']
                    if r['path'] == 'human_eye_plugin/blender_host.py')
    return dict(protocol='single-read-surface-candidates-v1', result_kind='acquisition_only_not_nearest_result',
                scope='independent_static_triangle_meshes_current_evaluated_surfaces', execution_authority=False,
                M3_qualification_performed=False, focal_id='focal', upper_seed_id=None, witness_upper_bound_m=None,
                binding=dict(host_source_sha256=host_sha, unit='m', coordinate_frame='world', frame=1,
                             same_main_thread_read=True, directory_sha256='a' * 64, scale_length=1.,
                             host_identity=dict(identity, capture_scope='complete_scene_meshes')),
                coverage=[dict(object_id=oid, disposition='retained') for oid in ids],
                capture=dict(source='blender', unit='m', coordinate_frame='world', revision='test-1',
                             meshes=items, capture_scope='surface_nearest_candidates',
                             host_identity=dict(identity, capture_scope='surface_nearest_candidates')))


def query(value, checkpoint=lambda stage: None, cache=None):
    work = {}
    result = tq.surface_nearest_result(value, cache or SpatialSceneCache(), checkpoint, diagnostics=work)
    return result, work


def squared(key):
    numerator, denominator, exponent = key
    return Fraction(numerator, denominator) * Fraction(2) ** exponent


class NearestProofTest(unittest.TestCase):
    def test_ties_new_incumbent_and_public_witness(self):
        data = packet([('focal', 0., 1), ('a', 1., 1), ('b', 1., 1), ('c', 2., 1),
                       ('d', -.5, 1), ('e', .5, 1), ('f', 1., 1)])
        with patch.object(tq._NearestSeparation, 'exclusion', return_value=None):
            exhaustive, _ = query(data)
        result, work = query(data)
        for field in result.keys() - {'excluded', 'coverage'}:
            self.assertEqual(result[field], exhaustive[field], field)
        self.assertEqual(result['nearest_ids'], ['d', 'e'])
        self.assertEqual(result['coverage'], dict(targets_excluding_focal=6, distance_valid=4,
                                                   unresolved=0, strictly_excluded=2))
        self.assertEqual(set(work['pairs']), {'a', 'b', 'd', 'e'})
        for oid, upper, lower in [('c', 'a', 2), ('f', 'd', Fraction(1, 2))]:
            proof = work['pretree_exclusions'][oid]
            self.assertEqual((proof['method'], proof['upper_peer_id']), ('witness_axis', upper))
            self.assertEqual(squared(proof['lower_sq_key']), lower)
            self.assertGreater(lower, squared(proof['upper_sq_key']))

    def test_adjacent_binary64_zero_and_absolute_distance(self):
        adjacent = math.nextafter(1., 2.)
        result, work = query(packet([('focal', 0., 1), ('a', 1., 1), ('b', -1., 1),
                                     ('c', adjacent, 1)], oblique=False))
        self.assertEqual(result['nearest_ids'], ['a', 'b'])
        self.assertEqual(squared(work['pretree_exclusions']['c']['lower_sq_key']), Fraction(adjacent) ** 2)
        result, work = query(packet([('focal', 0., 1), ('a', 0., 1), ('b', 0., 1),
                                     ('c', 1., 1)], oblique=False))
        self.assertEqual((result['distance_m'], result['nearest_ids']), (0., ['a', 'b']))
        self.assertEqual(work['pretree_exclusions']['c']['method'], 'referenced_aabb')

    def test_unresolved_not_cached_or_hidden_across_edits(self):
        cache = SpatialSceneCache()
        data = packet([('focal', 0., 1), ('a', 1., 1), ('b', 2., 1), ('c', 3., 4096)])
        first, work = query(data, cache=cache)
        self.assertEqual((first['status'], first['nearest_ids'], first['unresolved']),
                         ('partial', None, {'c': 'surface_geometry_work_limit'}))
        self.assertIn('b', work['pretree_exclusions'])
        data['capture']['meshes'][2]['vertices'] = plane(.25)
        repeat, work = query(data, cache=cache)
        self.assertEqual(repeat['best_known_ids'], ['b'])
        self.assertIn('b', work['pairs'])
        self.assertEqual(repeat['unresolved'], first['unresolved'])

    def test_cancellation_during_projection_and_retry(self):
        data = packet([('focal', 0., 1), ('a', 1., 1), ('b', 2., 1)])
        cache = SpatialSceneCache()
        def cancel(stage):
            if stage == 'surface_nearest_axis_projection':
                raise TimeoutError(stage)
        with self.assertRaisesRegex(TimeoutError, 'axis_projection'):
            query(data, cancel, cache)
        result, work = query(data, cache=cache)
        self.assertEqual(result['nearest_ids'], ['a'])
        self.assertEqual(work['cache_hits'], 1)
        self.assertEqual(work['pretree_exclusions']['b']['method'], 'witness_axis')

    def test_referenced_rows_exponent_guard_and_exact_intervals(self):
        rng = random.Random(51051)
        for _ in range(100):
            exp = rng.randrange(-125, 126)
            coords = [[math.ldexp(rng.randrange(-511, 512), exp + rng.randrange(-5, 6))
                       for _ in range(3)] for _ in range(9)]
            indices = [0, 3, 8]
            mesh = SimpleNamespace(vertices=np.array(coords), faces=np.array([indices]))
            # A loose row may be extreme; it cannot participate in a surface proof.
            mesh.vertices[4] = np.finfo(np.float64).max
            b = tq._ReferencedSurfaceBounds(mesh, lambda s: None)
            axis = tuple(rng.randrange(-31, 32) for _ in range(3))
            bounds = b.project(axis, lambda s: None)
            oracle = [sum(Fraction(v) * k for v, k in zip(coords[i], axis)) for i in indices]
            self.assertEqual(tuple(Fraction(v, 1 << b.scale) for v in bounds), (min(oracle), max(oracle)))
        mesh.vertices[3, 0] = math.ulp(0.)
        self.assertIsNone(tq._ReferencedSurfaceBounds(mesh, lambda s: None).points)

    def test_other_representations_and_invalid_rows_defer_to_the_pair_kernel(self):
        vertices = np.array(plane(0.))
        for verts, faces in [(vertices.tolist(), [[0, 1, 2]]), (vertices, np.array([[-1, 1, 2]])),
                             (vertices, np.array([[0, 1, 12]])), (vertices, np.array([[0., 1., 2.]])),
                             (np.full((3, 3), np.nan), np.array([[0, 1, 2]]))]:
            bounds = tq._ReferencedSurfaceBounds(SimpleNamespace(vertices=verts, faces=faces), lambda s: None)
            self.assertIsNone(bounds.points)


class FallbackFeatureTest(unittest.TestCase):
    @staticmethod
    def evaluate(left, right, *, fast, cap):
        trace = hashlib.sha256()
        def checkpoint(stage):
            trace.update(stage.encode() + b'\0')
        with patch.object(legacy, 'MAX_WORK_UNITS', cap):
            result = legacy.measure_surface_proximity(left, right, checkpoint, retain_exact_rank=True,
                retain_witness_triangles=True, _select_features=surface._bounded_032_features if fast else None)
        return result, trace.hexdigest()

    def test_feature_work_order_budget_edges_and_degeneracies(self):
        rng = random.Random(512)
        def mesh(offset):
            points = []
            for i in range(18):
                a = tuple(rng.randint(-8, 8) for _ in range(3))
                b = a if i % 4 == 0 else tuple(rng.randint(-8, 8) for _ in range(3))
                c = b if i % 3 == 0 else tuple(rng.randint(-8, 8) for _ in range(3))
                points.extend((x, y, z + offset) for x, y, z in (a, b, c))
            return SimpleNamespace(vertices=points, faces=[(i, i+1, i+2) for i in range(0, len(points), 3)])
        a = mesh(0)
        for offset in (0, 20):
            b = mesh(offset)
            ordinary = self.evaluate(a, b, fast=False, cap=legacy.MAX_WORK_UNITS)
            self.assertTrue(ordinary[0]['measurement_valid'])
            cost = ordinary[0]['work']['work_units']
            for cap in (cost // 2, cost - 1, cost, cost + 1, legacy.MAX_WORK_UNITS):
                self.assertEqual(self.evaluate(a, b, fast=True, cap=cap),
                                 self.evaluate(a, b, fast=False, cap=cap))

    def test_feature_admission_at_signed_limits(self):
        limit = surface._FAST_COORD_LIMIT
        def roots(low, high):
            return (((low, 0, 0), (high, 0, 0)), ((0, 0, 0), (0, 0, 0)))
        self.assertIsNotNone(surface._bounded_032_features(roots(1-limit, limit-1)))
        self.assertIsNone(surface._bounded_032_features(roots(-limit, 0)))
        self.assertIsNone(surface._bounded_032_features(roots(0, limit)))

    def test_integer_features_near_bit_bound_against_checked_predicates(self):
        rng = random.Random(5032)
        for bits in (2, 53, 250, 499):
            size = 1 << bits
            bounds = ((-size, -size, -size), (size, size, size))
            features = surface._bounded_032_features((bounds, bounds))
            for i in range(24):
                # Separate the sides in Z to exercise finite closest features.
                points = [tuple(rng.randrange(-size, size) for _ in range(2)) +
                          (rng.randrange(-size, 0) if j < 3 else rng.randrange(0, size),)
                          for j in range(6)]
                if i % 4 == 0:
                    points[2] = points[1]
                if i % 6 == 0:
                    points[3] = points[4] = points[5]
                left, right = surface._build_fast_triangles([(0,1,2), (3,4,5)], points)
                trace, fast_trace = [], []
                old_work = legacy._Work(trace.append, {})
                new_work = legacy._Work(fast_trace.append, {})
                best = (1, 3, ('prior',)) if i % 3 == 0 else None
                ref = legacy._nearest_pair(left, right, best, old_work)
                self.assertEqual(legacy._nearest_pair(left, right, best, new_work, feature_tests=features), ref)
                self.assertEqual((new_work.counts, fast_trace), (old_work.counts, trace))


if __name__ == '__main__':
    unittest.main()
