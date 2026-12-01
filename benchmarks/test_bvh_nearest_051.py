import math
import random
import unittest
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from human_eye_plugin import task_query as tq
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


if __name__ == '__main__':
    unittest.main()
