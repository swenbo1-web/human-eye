"""Request-local adoption of the pinned M3/045 B3 proof for current nearest."""

from contextlib import contextmanager
from math import isfinite
from time import perf_counter_ns
from types import SimpleNamespace

import numpy as np

from . import surface_batch_preproof as m3
from .surface_proximity import MAX_FACES, _compare_distance_keys, _float_dyadic, _sub_dyadic


# Freeze one separate allowance for proof preparation/validation and projection.
# It never raises the native per-pair cap or extends the parent request deadline.
PROOF_WORK_LIMIT = 65536
PROOF_TIME_LIMIT_NS = 100_000_000
PROOF_PARENT_REMAINING_RESERVE_S = 0.015


class _ProofUnavailable(Exception):
    """A bounded optional proof fell back; the stock pair still runs."""


class CurrentNearestProof:
    def __init__(self, focal_mesh, checkpoint, fingerprint, directory_sha256, catalog_excluded):
        self.focal_mesh = focal_mesh
        self.checkpoint = checkpoint
        self.fingerprint = fingerprint
        self.target_entry = None
        self.target_memo = {}
        self.epoch = 0
        self.incumbent = None
        self.axis = None
        self.work = dict(
            source_binding=dict(scene_fingerprint=fingerprint, directory_sha256=directory_sha256),
            catalog_strictly_excluded=catalog_excluded, certified_strictly_excluded=0,
            max_work_units=PROOF_WORK_LIMIT, max_elapsed_ns=PROOF_TIME_LIMIT_NS,
            parent_remaining_reserve_s=PROOF_PARENT_REMAINING_RESERVE_S,
            elapsed_ns=0, work_units=0, work_by_stage={}, elapsed_ns_by_stage={},
            helper_work={}, attempts=0, deferrals={}, current_incumbents=[], certificates=[],
        )
        self._local_stop_ns = 0

    def _check(self, stage):
        remaining = self.checkpoint(stage)
        if remaining is not None and remaining <= PROOF_PARENT_REMAINING_RESERVE_S:
            raise _ProofUnavailable('parent_budget_reserve')
        if perf_counter_ns() >= self._local_stop_ns:
            raise _ProofUnavailable('local_proof_time_limit')

    def _charge(self, kind, count):
        self._check('surface_nearest_preproof_' + kind)
        work = self.work
        if work['work_units'] + count > PROOF_WORK_LIMIT:
            raise _ProofUnavailable('local_proof_work_limit')
        work['work_units'] += count
        stages = work['work_by_stage']
        stages[kind] = stages.get(kind, 0) + count

    def _defer(self, reason):
        counts = self.work['deferrals']
        counts[reason] = counts.get(reason, 0) + 1

    @contextmanager
    def _optional(self, stage):
        start = perf_counter_ns()
        self._local_stop_ns = start + PROOF_TIME_LIMIT_NS - self.work['elapsed_ns']
        try:
            self._check('surface_nearest_preproof_' + stage)
            yield
            self._check('surface_nearest_preproof_' + stage + '_complete')
        finally:
            elapsed = perf_counter_ns() - start
            self.work['elapsed_ns'] += elapsed
            stages = self.work['elapsed_ns_by_stage']
            stages[stage] = stages.get(stage, 0) + elapsed

    def _prepare(self, mesh):
        vertices, faces = mesh.vertices, mesh.faces
        if (type(faces) is not np.ndarray or faces.ndim != 2 or faces.shape[1] != 3
                or faces.dtype.kind not in 'iu' or not len(faces)
                or type(vertices) is not np.ndarray or vertices.ndim != 2
                or vertices.shape[1] != 3 or vertices.dtype != np.float64):
            raise _ProofUnavailable('unsupported_current_triangle_source')
        self._charge('face_references', 4 * len(faces))
        if int(faces.min()) < 0 or int(faces.max()) >= len(vertices):
            raise _ProofUnavailable('invalid_current_triangle_references')
        rows = np.unique(faces)
        self._charge('referenced_vertices', 3 * len(rows))
        selected = vertices[rows]
        if not np.isfinite(selected).all():
            raise _ProofUnavailable('nonfinite_current_triangle_source')
        with np.errstate(all='ignore'):
            exponents = np.frexp(selected[selected != 0.0])[1]
        lo = int(exponents.min()) - 53 if exponents.size else None
        hi = int(exponents.max()) - 53 if exponents.size else None
        if lo is not None and (lo < m3.MIN_PREPROOF_EXP or hi > m3.MAX_PREPROOF_EXP
                               or hi - lo > m3.MAX_PREPROOF_EXP_SPAN):
            raise _ProofUnavailable('preproof_extreme_exponent')
        self._check('surface_nearest_preproof_source_validated')
        return dict(
            mesh=SimpleNamespace(vertices=selected.tolist()),
            min_exp=lo, preproof_eligible=True, source_sha256=self.fingerprint,
            referenced_bounds=(selected.min(axis=0).tolist(), selected.max(axis=0).tolist()),
        )

    def _measure_helper(self, result):
        totals = self.work['helper_work']
        for key, value in result['work'].items():
            totals[key] = totals.get(key, 0) + value
        reason = result.get('deferred_reason')
        if reason:
            self._defer(reason)

    @staticmethod
    def _witness_axis(left, right):
        # These points only select an axis.  They never define the upper
        # distance.  Source interval projections on ANY nonzero axis are safe.
        delta = [_sub_dyadic(_float_dyadic(b), _float_dyadic(a)) for a, b in zip(left, right)]
        nonzero_exp = [exp for coeff, exp in delta if coeff]
        if not nonzero_exp:
            return None
        common_exp = min(nonzero_exp)
        if any(coeff and coeff.bit_length() + exp - common_exp > m3.MAX_BITS for coeff, exp in delta):
            return None
        return m3.canonicalize_exact_axis(
            tuple(coeff << (exp - common_exp) if coeff else 0 for coeff, exp in delta))

    def consider(self, oid, measurement):
        key = measurement.get('_exact_distance_sq')
        if (measurement.get('measurement_valid') is not True
                or measurement.get('witness_status') != 'measured' or type(key) is not list
                or len(key) != 3 or any(type(item) is not int for item in key)
                or not 0 <= key[0] or not 0 < key[1]
                or any(item.bit_length() > m3.MAX_BITS for item in key[:2])
                or abs(key[2]) > m3.MAX_BITS):
            return
        left, right = measurement.get('point_a_world'), measurement.get('point_b_world')
        if any(type(point) is not list or len(point) != 3 or not all(map(isfinite, point))
               for point in (left, right)):
            return
        try:
            with self._optional('incumbent_validation'):
                self._charge('incumbent_key', 1)
                if self.incumbent is not None and _compare_distance_keys(
                        key, self.incumbent['upper_bound_sq_key'], self._check) >= 0:
                    return
                self._charge('incumbent_direction', 6)
                axis = self._witness_axis(left, right)
                incumbent = dict(measured_object_id=oid, upper_bound_sq_key=key,
                                 point_a_world=left, point_b_world=right, axis=axis)
        except _ProofUnavailable as fallback:
            self._defer(str(fallback))
            return
        self.axis = axis
        self.incumbent = incumbent
        self.epoch += 1
        self.target_memo.clear()
        self.work['current_incumbents'].append(incumbent)

    def certify(self, peer):
        if self.incumbent is None:
            return False
        if not len(peer.faces) or len(self.focal_mesh.faces) + len(peer.faces) > MAX_FACES:
            self._defer('original_pair_face_domain')
            return False
        self.work['attempts'] += 1
        try:
            with self._optional('candidate_proof'):
                if self.target_entry is None:
                    self.target_entry = self._prepare(self.focal_mesh)
                target, peer_entry = self.target_entry, self._prepare(peer)
                key = self.incumbent['upper_bound_sq_key']
                self._charge('aabb', 1)
                proof = m3.check_pretree_root_aabb_exclusion(target, peer_entry, key, self._check)
                self._measure_helper(proof)
                if not proof['excluded'] and self.axis is not None:
                    memo_key = (self.fingerprint, self.axis)
                    target_projection = len(target['mesh'].vertices) if memo_key not in self.target_memo else 0
                    self._charge('axis_projection', 1 + target_projection + len(peer_entry['mesh'].vertices))
                    proof = m3.check_pretree_root_axis_exclusion(
                        target, peer_entry, self.axis, key, self._check,
                        target_memo=self.target_memo, axis_epoch=self.epoch,
                        axis_source_peer_id=self.incumbent['measured_object_id'])
                    self._measure_helper(proof)
                if not proof['excluded']:
                    return False
                self._charge('certificate_validation', 1)
                receipt = proof['proof_receipt']
                if receipt['strict_inequality_verified'] is not True or receipt['upper_bound_sq_key'] != key:
                    raise _ProofUnavailable('unverified_helper_receipt')
        except _ProofUnavailable as fallback:
            self._defer(str(fallback))
            return False
        self.work['certified_strictly_excluded'] += 1
        self.work['certificates'].append(dict(
            excluded_object_id=peer.object_id, incumbent_object_id=self.incumbent['measured_object_id'],
            axis_epoch=self.epoch, proof_kind=proof['proof_kind'], proof_receipt=receipt,
        ))
        return True
