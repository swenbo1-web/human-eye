"""M3 BVH 060-P1 Comprehensive Contract Test Suite (050 -> 060 atop origin/main).

Covers all integrated optimizations without bare asserts (identical under -O):
- 050-P0: _CacheBuildBudget.checkpoint, _CREDIT_ATTEMPT_OBSERVER, contained_zero_fifo, _use_032_surface parity
- 051: pre-tree _NearestSeparation (AABB + focal-memoized witness axis), ties/zero/unresolved/cancel, 032 bounded features
- 052: 032 root-bounded exact plane/AABB predicates, BlenderSceneHost marshal snapshot isolation & budget checks
- 054: 032 bounded 1D crossing-axis interval separation & explicit contact geometry parity
- 055: BlenderSceneHost._nearest_delta_json & SceneDeltaDecoder._decode(owned_payload=True) ownership isolation
- 056: _ScanTreeCache translation-equivalent tree reuse & early-exit prefix / failed-build exclusion
- 060: R3 bounded first-contact slice _intersection_with_planes(..., fast_ints=True, first_only=True) differential parity
"""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
from functools import partial
import hashlib
import itertools
import json
import math
from pathlib import Path
import random
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from human_eye_plugin import (
    _surface_proximity_032 as legacy,
    runtime_identity,
    surface_geometry as cur_sg,
    surface_proximity as cur_sp,
    task_query as cur_tq,
)
from human_eye_plugin.scene_cache import SpatialSceneCache
from human_eye_plugin.scene_residency import SceneDeltaDecoder
from verification.test_m4_capture_001 import capture as m4_capture, m as blender_host_mod
from verification.test_source_region_display_host import display_fixture


class _CancelStop(RuntimeError):
    pass


def _plane_tris(offset, *, oblique=True):
    if oblique:
        return [[-3., 3. + offset, 0.], [3., -3. + offset, 0.], [-3., 3. + offset, 1.]]
    return [[offset, 0., 0.], [offset, 1., 0.], [offset, 0., 1.]]


def _nearest_packet(rows, *, oblique=True):
    items = [
        dict(
            object_id=oid,
            name=oid,
            mark_label=str(i),
            vertices=_plane_tris(offset, oblique=oblique),
            faces=[[0, 1, 2]] * count,
        )
        for i, (oid, offset, count) in enumerate(rows)
    ]
    ids = {item['name']: 'instance-' + item['name'] for item in items}
    identity = dict(schema_version='1.0', document_epoch='unit-test', object_instances=ids)
    host_sha = next(
        r['sha256'] for r in runtime_identity.runtime_identity()['source_files']
        if r['path'] == 'human_eye_plugin/blender_host.py'
    )
    return dict(
        protocol='single-read-surface-candidates-v1',
        result_kind='acquisition_only_not_nearest_result',
        scope='independent_static_triangle_meshes_current_evaluated_surfaces',
        execution_authority=False,
        M3_qualification_performed=False,
        focal_id='focal',
        upper_seed_id=None,
        witness_upper_bound_m=None,
        binding=dict(
            host_source_sha256=host_sha,
            unit='m',
            coordinate_frame='world',
            frame=1,
            same_main_thread_read=True,
            directory_sha256='a' * 64,
            scale_length=1.,
            host_identity=dict(identity, capture_scope='complete_scene_meshes'),
        ),
        coverage=[dict(object_id=oid, disposition='retained') for oid in ids],
        capture=dict(
            source='blender',
            unit='m',
            coordinate_frame='world',
            revision='test-1',
            meshes=items,
            capture_scope='surface_nearest_candidates',
            host_identity=dict(identity, capture_scope='surface_nearest_candidates'),
        ),
    )


def _run_nearest(packet, checkpoint=lambda _stage: None, cache=None):
    work = {}
    res = cur_tq.surface_nearest_result(
        packet, cache or SpatialSceneCache(), checkpoint, diagnostics=work
    )
    return res, work


def _sq_frac(key):
    return Fraction(key[0], key[1]) * (Fraction(2) ** key[2])


class _Ticks:
    def __init__(self):
        self.events = []

    def tick(self, stage, amount=1):
        self.events.append((stage, amount))


class _ScanLedger:
    def __init__(self, stop=None):
        self.events = []
        self.stop = stop

    def consume(self, amount, stage):
        self.events.append((amount, stage))
        if len(self.events) == self.stop:
            raise InterruptedError(stage)

    def checkpoint(self, stage):
        self.consume(None, stage)


def _scan_boxes(count, shift=(0, 0, 0), scale=1, edit=-1):
    rows = []
    for i in range(count):
        p = (i % 5, (i * 7) % 31, (i * 13) % 17)
        lo = tuple(value * scale + offset for value, offset in zip(p, shift))
        hi = tuple(value + scale * (1 + i % 3) for value in lo)
        if i == edit:
            hi = (hi[0] + 1, hi[1], hi[2])
        rows.append((*lo, *hi, *(a + b for a, b in zip(lo, hi))))
    return rows


class TestP0CoreContracts(unittest.TestCase):
    def tearDown(self):
        cur_sp._CREDIT_ATTEMPT_OBSERVER = None

    def test_01_cache_build_budget_checkpoint_forwarding_n512(self):
        """050-P0: _CacheBuildBudget forwards checkpoints inside _build_sah_bvh for n >= 512."""
        verts_a = []
        for j in range(2):
            for i in range(261):
                x = i / 260.0
                y = j * 0.25
                z = 0.04 * math.sin(6.0 * x) + 0.01 * j
                verts_a.append((x, y, z))
        row = 261
        faces_a = []
        for i in range(260):
            faces_a.extend([(i, i + 1, i + 1 + row), (i, i + 1 + row, i + row)])
        verts_b = []
        for j in range(2):
            for i in range(6):
                x = i / 5.0
                y = j * 0.25
                z = 0.25 + 0.04 * math.sin(6.0 * x) + 0.01 * j
                verts_b.append((x, y, z))
        faces_b = []
        for i in range(5):
            faces_b.extend([(i, i + 1, i + 7), (i, i + 7, i + 6)])
        left = SimpleNamespace(vertices=tuple(verts_a), faces=tuple(faces_a))
        right = SimpleNamespace(vertices=tuple(verts_b), faces=tuple(faces_b))
        stages = []
        cache = {}
        res = cur_sp.measure_surface_proximity(
            left, right, stages.append, retain_exact_rank=True, _mesh_cache=cache
        )
        self.assertTrue(res['measurement_valid'], res.get('reason'))
        self.assertEqual(res['work'].get('solver_path'), 'r3')
        self.assertIn('surface_proximity_surface_bvh_build', stages)

        seen = 0
        def cancel_cp(stage):
            nonlocal seen
            if stage == 'surface_proximity_surface_bvh_build':
                seen += 1
                if seen == 2:
                    raise _CancelStop('cancel_mid_sah')

        cache2 = {}
        with self.assertRaises(_CancelStop):
            cur_sp.measure_surface_proximity(
                left, right, cancel_cp, retain_exact_rank=True, _mesh_cache=cache2
            )

    def test_02_credit_observer_prefix_invariant(self):
        """050-P0: Inline _FastWitnessProjection emits credit events with non-negative prefix balance."""
        events = []
        cur_sp._CREDIT_ATTEMPT_OBSERVER = events.append
        ca, sa = math.cos(0.45), math.sin(0.45)
        def rect_plate(nx, ny, z_off, rev=False):
            vs, fs = [], []
            for j in range(ny + 1):
                for i in range(nx + 1):
                    x, y = i / nx, j / ny
                    z = z_off + 0.08 * math.sin(3.0 * x) + 0.05 * y
                    vs.append((x * ca - y * sa, x * sa + y * ca, z))
            row = nx + 1
            for j in range(ny):
                for i in range(nx):
                    a = j * row + i
                    b, c, d = a + 1, a + 1 + row, a + row
                    fs.extend([(a, c, b), (a, d, c)] if rev else [(a, b, c), (a, c, d)])
            return tuple(vs), tuple(fs)

        va, fa = rect_plate(9, 5, 0.0)
        vb, fb = rect_plate(9, 5, 0.4, rev=True)
        left = SimpleNamespace(vertices=va, faces=fa)
        right = SimpleNamespace(vertices=vb, faces=fb)
        res = cur_sp.measure_surface_proximity(left, right, lambda _s: None, retain_exact_rank=True)
        self.assertTrue(res['measurement_valid'], res.get('reason'))
        kinds = {e['kind'] for e in events}
        self.assertTrue(bool(kinds & {'node_box', 'node_slab', 'try_run'}), kinds)
        spent_acc = 0
        for e in events:
            self.assertGreaterEqual(e['available_credit'], 0)
            if e['phase'] == 'settle':
                self.assertLessEqual(e['actual'], e['upper'])
                spent_acc += e['actual']
                self.assertEqual(e['spent'], spent_acc)

        events.clear()
        def stop_wp(stage):
            if stage == 'surface_proximity_witness_projection_tests':
                raise _CancelStop(stage)
        with self.assertRaises(_CancelStop):
            cur_sp.measure_surface_proximity(left, right, stop_wp)
        settles = [e for e in events if e['phase'] == 'settle']
        self.assertGreaterEqual(len(settles), 1)
        self.assertGreaterEqual(settles[-1]['balance'], 0)


class Test051NearestAnd032FeatureContracts(unittest.TestCase):
    def test_03_pretree_ties_incumbent_and_public_witness(self):
        """051: surface_nearest_result preserves ties, updates incumbent axis, and certifies lower > upper."""
        data = _nearest_packet([
            ('focal', 0., 1), ('a', 1., 1), ('b', 1., 1), ('c', 2., 1),
            ('d', -.5, 1), ('e', .5, 1), ('f', 1., 1),
        ])
        with patch.object(cur_tq._NearestSeparation, 'exclusion', return_value=None):
            exhaustive, _ = _run_nearest(data)
        result, work = _run_nearest(data)
        for field in result.keys() - {'excluded', 'coverage'}:
            self.assertEqual(result[field], exhaustive[field], field)
        self.assertEqual(result['nearest_ids'], ['d', 'e'])
        self.assertEqual(
            result['coverage'],
            dict(targets_excluding_focal=6, distance_valid=4, unresolved=0, strictly_excluded=2),
        )
        self.assertEqual(set(work['pairs']), {'a', 'b', 'd', 'e'})
        for oid, upper, lower in [('c', 'a', 2), ('f', 'd', Fraction(1, 2))]:
            proof = work['pretree_exclusions'][oid]
            self.assertEqual((proof['method'], proof['upper_peer_id']), ('witness_axis', upper))
            self.assertEqual(_sq_frac(proof['lower_sq_key']), lower)
            self.assertGreater(lower, _sq_frac(proof['upper_sq_key']))

    def test_04_pretree_adjacent_binary64_zero_unresolved_and_cancel(self):
        """051: adjacent float64, zero-distance AABB proof, unresolved preservation, and mid-projection cancel."""
        adjacent = math.nextafter(1., 2.)
        result, work = _run_nearest(_nearest_packet(
            [('focal', 0., 1), ('a', 1., 1), ('b', -1., 1), ('c', adjacent, 1)], oblique=False
        ))
        self.assertEqual(result['nearest_ids'], ['a', 'b'])
        self.assertEqual(_sq_frac(work['pretree_exclusions']['c']['lower_sq_key']), Fraction(adjacent) ** 2)

        zero_res, zero_work = _run_nearest(_nearest_packet(
            [('focal', 0., 1), ('a', 0., 1), ('b', 0., 1), ('c', 1., 1)], oblique=False
        ))
        self.assertEqual((zero_res['distance_m'], zero_res['nearest_ids']), (0., ['a', 'b']))
        self.assertEqual(zero_work['pretree_exclusions']['c']['method'], 'referenced_aabb')

        cache = SpatialSceneCache()
        partial_pkt = _nearest_packet([('focal', 0., 1), ('a', 1., 1), ('b', 2., 1), ('c', 3., 4096)])
        first, first_work = _run_nearest(partial_pkt, cache=cache)
        self.assertEqual((first['status'], first['nearest_ids'], first['unresolved']),
                         ('partial', None, {'c': 'surface_geometry_work_limit'}))
        self.assertIn('b', first_work['pretree_exclusions'])
        partial_pkt['capture']['meshes'][2]['vertices'] = _plane_tris(.25)
        repeat, rep_work = _run_nearest(partial_pkt, cache=cache)
        self.assertEqual(repeat['best_known_ids'], ['b'])
        self.assertIn('b', rep_work['pairs'])
        self.assertEqual(repeat['unresolved'], first['unresolved'])

        # Cancel during axis projection & retry cleanly
        cp_cache = SpatialSceneCache()
        cp_pkt = _nearest_packet([('focal', 0., 1), ('a', 1., 1), ('b', 2., 1)])
        def stop_proj(stage):
            if stage == 'surface_nearest_axis_projection':
                raise _CancelStop(stage)
        with self.assertRaises(_CancelStop):
            _run_nearest(cp_pkt, stop_proj, cp_cache)
        res_ok, work_ok = _run_nearest(cp_pkt, cache=cp_cache)
        self.assertEqual(res_ok['nearest_ids'], ['a'])
        self.assertEqual(work_ok['cache_hits'], 1)
        self.assertEqual(work_ok['pretree_exclusions']['b']['method'], 'witness_axis')

    def test_05_referenced_bounds_guard_and_032_features(self):
        """051: referenced bounds subnormal/non-array guards + 032 bounded integer feature parity."""
        rng = random.Random(51051)
        for _ in range(60):
            exp = rng.randrange(-125, 126)
            coords = [[math.ldexp(rng.randrange(-511, 512), exp + rng.randrange(-5, 6))
                       for _ in range(3)] for _ in range(9)]
            indices = [0, 3, 8]
            mesh = SimpleNamespace(vertices=np.array(coords), faces=np.array([indices]))
            mesh.vertices[4] = np.finfo(np.float64).max
            b = cur_tq._ReferencedSurfaceBounds(mesh, lambda _s: None)
            axis = tuple(rng.randrange(-31, 32) for _ in range(3))
            bounds = b.project(axis, lambda _s: None)
            oracle = [sum(Fraction(v) * k for v, k in zip(coords[i], axis)) for i in indices]
            self.assertEqual(tuple(Fraction(v, 1 << b.scale) for v in bounds), (min(oracle), max(oracle)))
        mesh.vertices[3, 0] = math.ulp(0.)
        self.assertIsNone(cur_tq._ReferencedSurfaceBounds(mesh, lambda _s: None).points)

        verts = np.array(_plane_tris(0.))
        for v_in, f_in in [
            (verts.tolist(), [[0, 1, 2]]),
            (verts, np.array([[-1, 1, 2]])),
            (verts, np.array([[0, 1, 12]])),
            (verts, np.array([[0., 1., 2.]])),
            (np.full((3, 3), np.nan), np.array([[0, 1, 2]])),
        ]:
            self.assertIsNone(cur_tq._ReferencedSurfaceBounds(SimpleNamespace(vertices=v_in, faces=f_in), lambda _s: None).points)

        # 032 bounded features near bit limits
        limit = cur_sp._FAST_COORD_LIMIT
        self.assertIsNotNone(cur_sp._bounded_032_features((((-limit + 1, 0, 0), (limit - 1, 0, 0)), ((0, 0, 0), (0, 0, 0)))))
        self.assertIsNone(cur_sp._bounded_032_features((((-limit, 0, 0), (0, 0, 0)), ((0, 0, 0), (0, 0, 0)))))
        rng2 = random.Random(5032)
        for bits in (2, 53, 250, 499):
            size = 1 << bits
            box = ((-size, -size, -size), (size, size, size))
            features = cur_sp._bounded_032_features((box, box))
            for i in range(16):
                pts = [tuple(rng2.randrange(-size, size) for _ in range(2))
                       + (rng2.randrange(-size, 0) if j < 3 else rng2.randrange(0, size),)
                       for j in range(6)]
                if i % 4 == 0:
                    pts[2] = pts[1]
                left, right = cur_sp._build_fast_triangles([(0, 1, 2), (3, 4, 5)], pts)
                tr_old, tr_new = [], []
                w_old = legacy._Work(tr_old.append, {})
                w_new = legacy._Work(tr_new.append, {})
                best = (1, 3, ('prior',)) if i % 3 == 0 else None
                ref = legacy._nearest_pair(left, right, best, w_old)
                got = legacy._nearest_pair(left, right, best, w_new, feature_tests=features)
                self.assertEqual(got, ref)
                self.assertEqual((w_new.counts, tr_new), (w_old.counts, tr_old))


class Test052And054And055Contracts(unittest.TestCase):
    def setUp(self):
        self.host, self.objects = display_fixture(resident=True)
        self.addCleanup(self.host.close_residency)

    def test_06_052_032_plane_and_box_predicates(self):
        """052: Root-bounded 032 integer plane/box predicates match checked predicates & ties."""
        rng = random.Random(520)
        for bits in (3, 53, 250, 499):
            size = 1 << bits
            for trial in range(20):
                pts = [tuple(rng.randrange(-size, size) for _ in range(3)) for _ in range(6)]
                if trial % 8 == 0:
                    pts[1] = pts[2]
                left, right = cur_sp._build_fast_triangles([(0, 1, 2), (3, 4, 5)], pts)
                denom = rng.randrange(1, size)
                for best in ((0, 1), (rng.randrange(size * size), denom)):
                    c_ord, f_ord = [], []
                    w_c = legacy._Work(c_ord.append, {})
                    w_f = legacy._Work(f_ord.append, {})
                    self.assertEqual(
                        cur_sp._triangle_plane_bounds(left, right, best, w_f, fast_ints=True),
                        legacy._triangle_plane_bounds(left, right, best, w_c),
                    )
                    self.assertEqual((w_f.counts, f_ord), (w_c.counts, c_ord))
                    self.assertEqual(
                        cur_sp._aabb_exceeds_best(left[4], right[4], best, fast_ints=True),
                        legacy._aabb_exceeds_best(left[4], right[4], best),
                    )

        side = (1 << 499) - 1
        pts = [(x, y, z) for z in (0, side) for x, y in ((0, 0), (side, 0), (0, side))]
        left, right = cur_sp._build_fast_triangles([(0, 1, 2), (3, 4, 5)], pts)
        for delta in (-1, 0, 1):
            best = (side * side * 3 + delta, 3)
            b_ref = legacy._Work(lambda _s: None, {})
            b_fast = legacy._Work(lambda _s: None, {})
            p_ref, _ = legacy._triangle_plane_bounds(left, right, best, b_ref)
            p_fast, _ = cur_sp._triangle_plane_bounds(left, right, best, b_fast, fast_ints=True)
            self.assertEqual((p_fast, p_ref), (delta == -1, delta == -1))
            self.assertEqual(b_fast.counts['plane_projection_tests'], 3 if p_fast else 6)
            self.assertEqual(cur_sp._aabb_exceeds_best(left[4], right[4], best, fast_ints=True), delta == -1)

    def test_07_052_055_snapshot_detachment_budget_and_delta_ownership(self):
        """052+055: marshal capture detachment, document budget checks, _nearest_delta_json & owned decode."""
        first = m4_capture(self.host)
        expected = deepcopy(first)
        first['capture']['meshes'][0]['vertices'][0][0] += 123
        first['coverage'][0]['witness']['triangle_world_m'][0][0] -= 456
        first['capture']['display_snapshot']['objects'].clear()
        first['binding']['host_identity']['object_instances'].clear()
        second = m4_capture(self.host)
        self.assertEqual(second, expected)
        self.assertEqual(self.host.residency_work()['nearest_cache_hits'], 1)

        size = len(json.dumps(expected, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode())
        self.host._residency.nearest.clear()
        with self.assertRaisesRegex(blender_host_mod.BlenderHostError, 'acquisition_document_budget_exceeded'):
            m4_capture(self.host, max_response_bytes=size - 1)
        self.assertFalse(self.host._residency.nearest)
        self.assertEqual(m4_capture(self.host, max_response_bytes=size), expected)

        # 055 byte-identical _nearest_delta_json & failed owned decode isolation
        decoder = SceneDeltaDecoder()
        for warm in (False, True):
            known = decoder.baseline() if warm else None
            public = self.host.capture_delta(expected, known)
            expected_wire = json.dumps(
                dict(protocol_version='1.0', id='p1', result=public),
                ensure_ascii=True, allow_nan=False, separators=(',', ':'),
            )
            wire = self.host._nearest_delta_json(expected, known, 'p1')
            self.assertEqual(wire, expected_wire)
            public['capture']['coverage'].clear()
            taken = decoder._decode(json.loads(wire)['result'], owned_payload=True)
            self.assertEqual(taken, expected)
            taken['coverage'].clear()
            taken['capture']['meshes'][0]['vertices'][0][0] += 99
            self.assertEqual(self.host._nearest_delta_json(expected, known, 'p1'), expected_wire)

        known_warm = decoder.baseline()
        pkt = self.host.capture_delta(expected, known_warm)
        broken = deepcopy(pkt)
        broken['capture']['capture']['meshes'][-1]['_scene_resource']['revision'] += 1
        with self.assertRaisesRegex(ValueError, 'missing_resource'):
            decoder._decode(broken, owned_payload=True)
        self.assertEqual(decoder.baseline(), known_warm)

    def test_08_054_bounded_slice_intervals_and_contacts(self):
        """054: 032 _crossing_axis_interval matches exact Fraction endpoints & keeps explicit witness/charges."""
        rng = random.Random(5401)
        for bits in (3, 53, 250, 499):
            bound = 1 << bits
            for trial in range(25):
                tri = [tuple(rng.randrange(-bound, bound) for _ in range(3)) for _ in range(3)]
                dists = [rng.randrange(1, bound ** 3) for _ in range(3)]
                dists[trial % 3] *= -1
                if trial % 2:
                    dists = [-d for d in dists]
                for axis in range(3):
                    endpoints = []
                    for i, j in ((0, 1), (1, 2), (2, 0)):
                        if dists[i] * dists[j] < 0:
                            t = Fraction(dists[i], dists[i] - dists[j])
                            endpoints.append(tri[i][axis] + t * (tri[j][axis] - tri[i][axis]))
                    interval = legacy._crossing_axis_interval(tri, dists, axis)
                    self.assertEqual([Fraction(*p) for p in interval], sorted(endpoints))

        a = ((0, 0, 0), (4, 0, 0), (0, 4, 0))
        controls = (
            ((1, 1, -1), (1, 1, 1), (1, 4, 1)),
            ((4, 0, 0), (4, 0, 1), (5, 0, 1)),
            ((0, 0, 0), (4, 0, 0), (2, 0, 1)),
            ((0, 0, 0), (2, 0, 0), (0, 2, 0)),
            ((5, 5, 0), (6, 5, 0), (5, 6, 0)),
            ((5, 0, -1), (5, 0, 1), (5, 4, 1)),
        )
        for b in controls:
            ev0, ev1 = [], []
            w0, w1 = legacy._Work(ev0.append, {}), legacy._Work(ev1.append, {})
            r0 = legacy._intersection(a, b, legacy._normal(a), legacy._normal(b), w0)
            r1 = legacy._intersection(a, b, legacy._normal(a), legacy._normal(b), w1, bounded_slices=True)
            self.assertEqual((r1, w1.counts, ev1), (r0, w0.counts, ev0))


class Test056And060ScanContracts(unittest.TestCase):
    def test_09_056_scan_tree_cache_translation_edit_and_cancel(self):
        """056: _ScanTreeCache reuses translated SAH trees with exact charges and clean cancel prefixes."""
        for n in (1, 7, 8, 65, 256, 257, 513):
            cache = cur_sp._ScanTreeCache()
            for j, shift in enumerate(((0, 0, 0), (7, -(1 << 120), 35), (0, 0, 0))):
                data = _scan_boxes(n, shift)
                old, new = _ScanLedger(), _ScanLedger()
                expected = cur_sg._bvh_from_flat_bounds(data, old, leaf_size=2)
                with patch.object(cur_sg, '_bvh_from_flat_bounds', wraps=cur_sg._bvh_from_flat_bounds) as build:
                    self.assertEqual(cache.root(data, new), expected)
                self.assertEqual(new.events, old.events)
                self.assertEqual(build.call_count, int(j == 0 or not 8 <= n <= 256))

        cache2 = cur_sp._ScanTreeCache()
        for data in (_scan_boxes(35), _scan_boxes(35, edit=17), list(reversed(_scan_boxes(35))), _scan_boxes(35, scale=2)):
            with patch.object(cur_sg, '_bvh_from_flat_bounds', wraps=cur_sg._bvh_from_flat_bounds) as build:
                root = cache2.root(data, _ScanLedger())
            self.assertEqual(build.call_count, 1)
            self.assertEqual(root, cur_sg._bvh_from_flat_bounds(data, _ScanLedger(), leaf_size=2))

        cache3 = cur_sp._ScanTreeCache()
        initial, shifted = _scan_boxes(35), _scan_boxes(35, (3, 8, -7))
        expected = _ScanLedger()
        cur_sg._bvh_from_flat_bounds(shifted, expected, leaf_size=2)
        for stop in range(1, len(expected.events) + 1):
            failed = _ScanLedger(stop)
            with self.assertRaises(InterruptedError):
                cache3.root(initial, failed)
            self.assertEqual(failed.events, expected.events[:stop])
            self.assertEqual(cache3.retained_faces, 0)

    def test_10_060_r3_bounded_first_contact_slice_parity(self):
        """060: R3 _intersection_with_planes(fast_ints=True, first_only=True) matches checked full first contact & ticks."""
        flat = ((0, 0, 0), (12, 0, 0), (0, 12, 0))
        others = [
            ((1, 1, -3), (1, 1, 5), (1, 8, 2)),
            ((6, 6, 0), (8, 6, -3), (6, 9, 3)),
            ((0, 0, 0), (12, 0, 0), (6, 0, 7)),
            ((0, 0, 0), (-5, 2, 3), (2, -5, 4)),
            ((5, 1, 0), (15, 1, 0), (2, 6, 0)),
            ((20, 20, -1), (20, 20, 1), (20, 23, 4)),
        ]
        for tri in others:
            for a in itertools.permutations(flat):
                for b in itertools.permutations(tri):
                    for l_tri, r_tri in ((a, b), (b, a)):
                        na, nb = cur_sp._normal(l_tri), cur_sp._normal(r_tri)
                        old, new = _Ticks(), _Ticks()
                        full, da, db = cur_sp._intersection_with_planes(l_tri, r_tri, na, nb, old)
                        fast, ha, hb = cur_sp._intersection_with_planes(
                            l_tri, r_tri, na, nb, new, fast_ints=True, first_only=True
                        )
                        self.assertEqual((fast[:1], ha, hb, new.events), (full[:1], da, db, old.events))

        rng = random.Random(6001)
        for bits in (6, 54, 161, 497):
            for _ in range(40):
                pts = [tuple(rng.randrange(-(1 << bits), 1 << bits) for _ in range(3)) for _ in range(6)]
                l_tri, r_tri = pts[:3], pts[3:]
                na, nb = cur_sp._normal(l_tri), cur_sp._normal(r_tri)
                if not (any(na) and any(nb)):
                    continue
                old, new = _Ticks(), _Ticks()
                full, da, db = cur_sp._intersection_with_planes(l_tri, r_tri, na, nb, old)
                fast, ha, hb = cur_sp._intersection_with_planes(
                    l_tri, r_tri, na, nb, new, fast_ints=True, first_only=True
                )
                self.assertEqual((fast[:1], ha, hb, new.events), (full[:1], da, db, old.events))

        # Unbounded fallback route must never call _first_bounded_contact
        a = ((0, 0, 0), (8, 0, 0), (0, 8, 0))
        b = ((2, 1, -1), (2, 1, 4), (2, 9, 3))
        with patch.object(cur_sp, '_first_bounded_contact', side_effect=AssertionError('wide route')):
            result, _, _ = cur_sp._intersection_with_planes(
                a, b, cur_sp._normal(a), cur_sp._normal(b), _Ticks(), first_only=True
            )
        self.assertTrue(result)


if __name__ == '__main__':
    unittest.main()
