"""Strict ten-direction integer projections and affine-segment certificates.

A failed certificate means exact-B fallback. No epsilon, rounded dot product,
triangle intersection surrogate, or continuous-validity assertion is used.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
import hashlib
from itertools import product
import json
import time

import numpy as np


DIRECTIONS = np.array([v for v in product((-1, 0, 1), repeat=3)
                       if sum(x != 0 for x in v) >= 2 and next(x for x in v if x) > 0], dtype=np.int64)
DIRECTIONS.flags.writeable = False
INTEGER_L1_LIMIT = (1 << 62) - 1


class _ProofFailure(Exception):
    pass


def _sha(array):
    a = np.ascontiguousarray(array)
    return hashlib.sha256((a.dtype.str + str(a.shape)).encode() + b"\0" + a.tobytes()).hexdigest()


def _hash_json(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _f64(value):
    array = np.asarray(value)
    if array.dtype != np.dtype("float64") or array.ndim != 2 or array.shape[1] != 3:
        raise _ProofFailure("actual_binary64_N_by_3_required")
    return array


def _minimal_grid_exponent(values):
    """Least significant nonzero dyadic bit, obtained from exact IEEE encodings."""
    bits = np.ascontiguousarray(values).view(np.uint64)
    exponent = ((bits >> np.uint64(52)) & np.uint64(2047)).astype(np.int64)
    fraction = bits & np.uint64((1 << 52) - 1)
    significand = np.where(exponent == 0, fraction, fraction | np.uint64(1 << 52))
    nonzero = significand != 0
    if not nonzero.any():
        return 0
    significand = significand[nonzero]
    low_bit = significand & (~significand + np.uint64(1))
    trailing = np.frexp(low_bit.astype(np.float64))[1].astype(np.int64) - 1
    power = np.where(exponent[nonzero] == 0, -1074, exponent[nonzero] - 1075)
    return int(np.min(power + trailing))


def checked_grid(values, *, require_binary32=True, grid_exponent=None):
    """Prove x=I*2**e exactly, and every direction dot/gap fits signed int64.

    Scaling by powers of two is verified by integer integrality and reverse
    reconstruction. Integers >2**53 can be exact encoded values: they are never
    summed as floats. uint64 L1 accumulation itself fits (three values <2**62).
    """
    a = _f64(values)
    if not a.size or not np.isfinite(a).all():
        raise _ProofFailure("empty_or_nonfinite_projection_scope")
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        binary32 = bool(np.array_equal(a.astype(np.float32).astype(np.float64), a))
    if require_binary32 and not binary32:
        raise _ProofFailure("not_exact_binary32_promoted_input")
    exponent = _minimal_grid_exponent(a) if grid_exponent is None else int(grid_exponent)
    if not -1074 <= exponent <= 1023:
        raise _ProofFailure("grid_exponent_outside_binary64_scaling_range")
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        scaled = np.ldexp(a, -exponent)
    if not np.isfinite(scaled).all() or np.any(np.abs(scaled) >= float(1 << 62)):
        raise _ProofFailure("shared_grid_integer_width_exceeds_int64_proof")
    if not np.array_equal(scaled, np.trunc(scaled)):
        raise _ProofFailure("coordinates_not_on_declared_dyadic_grid")
    integers = scaled.astype(np.int64)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        reconstructed = np.ldexp(integers.astype(np.float64), exponent)
    if not np.array_equal(reconstructed, a):
        raise _ProofFailure("exact_grid_reverse_roundtrip_failed")
    l1 = np.abs(integers).astype(np.uint64).sum(axis=1, dtype=np.uint64)
    largest = int(l1.max(initial=0))
    if largest > INTEGER_L1_LIMIT:
        raise _ProofFailure("three_term_integer_dot_width_not_proven")
    proof = {"grid_exponent": exponent, "grid_definition": "actual_coordinate = signed_integer * 2**grid_exponent",
             "checked_coordinate_count": int(a.size), "maximum_vertex_integer_L1": largest,
             "maximum_integer_L1_bits": largest.bit_length(), "integer_L1_limit": INTEGER_L1_LIMIT,
             "binary32_promotion_exact": binary32, "binary32_required": bool(require_binary32),
             "float64_dot_also_exact_from_width": largest <= (1 << 53),
             "integer_dot_exact": True, "integer_gap_subtraction_exact": True,
             "reverse_grid_roundtrip_exact": True, "projection_rounding_error_source_units": 0,
             "input_error_relative_to_frozen_numeric_coordinates": 0,
             "signed_zero": "same real coordinate; original encodings remain bound by input SHA"}
    integers.flags.writeable = False
    return integers, proof


def _key(value):
    if len(value) == 2 and isinstance(value[1], (tuple, list, np.ndarray)):
        return (None if value[0] is None else int(value[0]), tuple(sorted(map(int, value[1]))))
    if len(value) == 4:
        return int(value[0]), tuple(sorted(map(int, value[1:])))
    raise ValueError("native key must be (polygon, source triple) or flat four integers")


class _Native:
    def __init__(self, faces, vertex_count, source_ids, native_keys):
        f = np.asarray(faces)
        ids = np.arange(vertex_count) if source_ids is None else np.asarray(source_ids)
        if f.ndim != 2 or f.shape[1] != 3 or not np.issubdtype(f.dtype, np.integer):
            raise ValueError("native integer triangles required")
        if ids.shape != (vertex_count,) or not np.issubdtype(ids.dtype, np.integer) or len(np.unique(ids)) != len(ids):
            raise ValueError("unique source vertex IDs required")
        if f.size and (f.min() < 0 or f.max() >= vertex_count):
            raise ValueError("triangle outside source vertices")
        self.faces = np.array(f, dtype=np.int64, copy=True)
        self.ids = np.array(ids, dtype=np.int64, copy=True)
        source_triples = [tuple(sorted(map(int, tri))) for tri in self.ids[self.faces]]
        self.keys = tuple((None, tri) for tri in source_triples) if native_keys is None else tuple(map(_key, native_keys))
        if len(self.keys) != len(self.faces):
            raise ValueError("one native key per triangle required")
        counts = Counter(self.keys)
        self.unique = np.array([counts[k] == 1 and k[1] == tri and len(set(tri)) == 3
                                for k, tri in zip(self.keys, source_triples)], dtype=bool)
        self.source_sets = tuple(frozenset(tri) for tri in source_triples)
        self.used, inverse = np.unique(self.faces.ravel(), return_inverse=True)
        self.local_faces = inverse.reshape(self.faces.shape)
        self.sha256 = _hash_json({"faces": _sha(self.faces), "source_ids": _sha(self.ids), "native_keys": self.keys})
        self.native_keys_supplied = native_keys is not None


def _valid_from_exact_grid(integers, local_faces):
    result = []
    for face in local_faces:
        a, b, c = [tuple(map(int, integers[i])) for i in face]
        u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
        result.append(any((u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])))
    return np.asarray(result, dtype=bool)


@dataclass(frozen=True)
class SeparationDecision:
    separated: bool
    reason: str
    direction_index: int | None = None
    direction: tuple | None = None
    orientation: str | None = None
    strict_gap_integer: int | None = None
    grid_exponent: int | None = None
    scope: str = "single_actual_state"
    binding_sha256: str | None = None
    endpoint_gaps_integer: tuple | None = None

    def to_dict(self):
        return asdict(self)


class FixedProjection:
    def __init__(self, vertices_f64, faces, *, source_ids=None, native_keys=None,
                 valid_triangles=None, require_binary32=True, grid_exponent=None):
        start, cpu = time.perf_counter(), time.process_time()
        self.ready, self.fallback_reason = False, None
        self.counts = Counter()
        self.grid_proof = None
        self.input_sha256 = _sha(np.asarray(vertices_f64))
        self.binding_sha256 = None
        self.validity_mode = "supplied_frozen_exact_validity_flags" if valid_triangles is not None else "exact_integer_normals_in_setup"
        try:
            vertices = _f64(vertices_f64)
            self.native = _Native(faces, len(vertices), source_ids, native_keys)
            scoped = vertices[self.native.used]
            self.integers, self.grid_proof = checked_grid(scoped, require_binary32=require_binary32, grid_exponent=grid_exponent)
            self.grid_exponent = self.grid_proof["grid_exponent"]
            if valid_triangles is None:
                self.valid = _valid_from_exact_grid(self.integers, self.native.local_faces)
            else:
                self.valid = np.asarray(valid_triangles, dtype=bool).copy()
                if self.valid.shape != (len(self.native.faces),):
                    raise ValueError("exact valid_triangles flags must match frozen native rows")
            vertex_dots = self.integers @ DIRECTIONS.T
            triangle_dots = vertex_dots[self.native.local_faces]
            self.lower, self.upper = triangle_dots.min(axis=1), triangle_dots.max(axis=1)
            self.binding_sha256 = _hash_json({"input_sha256": self.input_sha256, "native_sha256": self.native.sha256,
                                              "directions": DIRECTIONS.tolist(), "grid_proof": self.grid_proof,
                                              "validity_sha256": _sha(self.valid)})
            for a in (self.valid, self.lower, self.upper):
                a.flags.writeable = False
            self.ready = True
        except _ProofFailure as error:
            self.fallback_reason = str(error)
        self.setup_wall_s, self.setup_cpu_s = time.perf_counter() - start, time.process_time() - cpu

    def _eligible(self, i, j):
        if not self.ready:
            return self.fallback_reason
        if i == j or min(i, j) < 0 or max(i, j) >= len(self.native.faces):
            raise ValueError("two distinct native triangle rows required")
        if not (self.native.unique[i] and self.native.unique[j]):
            return "native_identity_not_unique_or_not_matching_source_vertices"
        if not (self.valid[i] and self.valid[j]):
            return "exact_degenerate_or_unqualified_native_triangle"
        if self.native.source_sets[i] & self.native.source_sets[j]:
            return "common_native_source_vertex_requires_exact_B"
        return None

    def separate(self, i, j):
        i, j = int(i), int(j)
        self.counts["queries"] += 1
        reason = self._eligible(i, j)
        if reason:
            self.counts[reason] += 1
            return SeparationDecision(False, reason, binding_sha256=self.binding_sha256)
        ab, ba = self.lower[j] - self.upper[i], self.lower[i] - self.upper[j]
        available = np.flatnonzero((ab > 0) | (ba > 0))
        if not len(available):
            self.counts["no_strict_fixed_direction"] += 1
            return SeparationDecision(False, "no_strict_fixed_direction", binding_sha256=self.binding_sha256)
        k = int(available[0])
        orientation = "a_before_b" if ab[k] > 0 else "b_before_a"
        gap = int(ab[k] if ab[k] > 0 else ba[k])
        self.counts["certificates"] += 1
        return SeparationDecision(True, "strict_exact_integer_projection", k, tuple(map(int, DIRECTIONS[k])),
                                  orientation, gap, self.grid_exponent, binding_sha256=self.binding_sha256)

    def report(self):
        return {"ready": self.ready, "fallback_reason": self.fallback_reason,
                "setup_wall_s": self.setup_wall_s, "setup_cpu_s": self.setup_cpu_s,
                "grid_proof": self.grid_proof, "input_sha256": self.input_sha256,
                "binding_sha256": self.binding_sha256, "validity_mode": self.validity_mode,
                "native_identity_sha256": self.native.sha256 if hasattr(self, "native") else None,
                "native_keys_supplied": self.native.native_keys_supplied if hasattr(self, "native") else None,
                "projected_vertex_count": len(self.native.used) if hasattr(self, "native") else 0,
                "direction_count": len(DIRECTIONS), "directions": DIRECTIONS.tolist(),
                "counters": dict(self.counts), "failed_certificate_is_not_intersection": True,
                "scope": "supplied native triangles only; source and predicate identity also checked by exact-B caller"}


class SegmentProjection:
    def __init__(self, v0, v1, faces, *, actual_samples=None, numerators=(1, 3, 5, 7), denominator=8,
                 source_ids=None, native_keys=None, valid_triangles=None, endpoint_native_keys=None):
        start, cpu = time.perf_counter(), time.process_time()
        self.ready, self.fallback_reason = False, None
        self.counts, self.samples, self.sample_projections = Counter(), {}, {}
        self.stage_proof, self.selected_error = {}, None
        self.selected_index = None
        self.numerators, self.denominator = tuple(map(int, numerators)), int(denominator)
        self.binding_sha256 = None
        self.p0 = self.p1 = None
        try:
            if self.numerators != (1, 3, 5, 7) or self.denominator != 8:
                raise _ProofFailure("only_frozen_numerators_1_3_5_7_over_8_supported")
            v0, v1 = _f64(v0), _f64(v1)
            if v0.shape != v1.shape:
                raise _ProofFailure("endpoint_vertex_identity_shape_mismatch")
            self.native = _Native(faces, len(v0), source_ids, native_keys)
            if endpoint_native_keys is not None:
                first, last = [tuple(map(_key, keys)) for keys in endpoint_native_keys]
                if first != last or first != self.native.keys:
                    raise _ProofFailure("endpoint_native_subdivision_identity_mismatch")
            scoped0, scoped1 = v0[self.native.used], v1[self.native.used]
            integers, common = checked_grid(np.vstack([scoped0, scoped1]), require_binary32=True)
            exponent = common["grid_exponent"]
            size = len(scoped0)
            i0, i1 = integers[:size], integers[size:]
            max_abs = int(np.abs(integers).max(initial=0))
            if max_abs > np.iinfo(np.int64).max // 14:
                raise _ProofFailure("dyadic_numerator_intermediate_int64_width_not_proven")
            difference = i1 - i0
            actual_delta = v1 - v0
            delta_integers, delta_proof = checked_grid(actual_delta[self.native.used], require_binary32=False, grid_exponent=exponent)
            if not np.array_equal(delta_integers, difference):
                raise _ProofFailure("actual_endpoint_subtraction_has_rounding_error")
            given = (dict(zip(self.numerators, actual_samples)) if actual_samples is not None and not isinstance(actual_samples, dict)
                     else actual_samples)
            if given is not None and set(given) != set(self.numerators):
                raise _ProofFailure("actual_sample_numerator_set_mismatch")
            if valid_triangles is None or np.asarray(valid_triangles).ndim == 1:
                endpoint_flags = [valid_triangles, valid_triangles]
                sample_flags = [valid_triangles] * 4
            else:
                flags = np.asarray(valid_triangles, dtype=bool)
                if flags.shape != (6, len(self.native.faces)):
                    raise ValueError("segment validity is one common mask or six endpoint/sample masks")
                endpoint_flags, sample_flags = flags[:2], flags[2:]
            self.p0 = FixedProjection(v0, faces, source_ids=source_ids, native_keys=native_keys,
                                      valid_triangles=endpoint_flags[0], grid_exponent=exponent)
            self.p1 = FixedProjection(v1, faces, source_ids=source_ids, native_keys=native_keys,
                                      valid_triangles=endpoint_flags[1], grid_exponent=exponent)
            if not (self.p0.ready and self.p1.ready):
                raise _ProofFailure("endpoint_projection_not_proven")
            sample_proofs = {}
            for index, n in enumerate(self.numerators):
                fraction = n / 8  # exactly encoded binary64.
                product_actual = actual_delta * fraction
                generated = v0 + product_actual
                product_grid, product_proof = checked_grid(product_actual[self.native.used], require_binary32=False,
                                                           grid_exponent=exponent - 3)
                if not np.array_equal(product_grid, difference * n):
                    raise _ProofFailure("actual_dyadic_product_has_rounding_error")
                exact_numerator = 8 * i0 + n * difference
                generated_grid, final_proof = checked_grid(generated[self.native.used], require_binary32=False,
                                                            grid_exponent=exponent - 3)
                if not np.array_equal(generated_grid, exact_numerator):
                    raise _ProofFailure("actual_final_interpolation_sum_has_rounding_error")
                actual = generated if given is None else _f64(given[n])
                if actual.shape != generated.shape or actual.tobytes() != generated.tobytes():
                    raise _ProofFailure("actual_sample_does_not_match_frozen_generator_bytes")
                self.samples[n] = np.array(actual, copy=True, order="C")
                self.samples[n].flags.writeable = False
                projection = FixedProjection(actual, faces, source_ids=source_ids, native_keys=native_keys,
                                               valid_triangles=sample_flags[index], require_binary32=False)
                self.sample_projections[n] = projection
                if not projection.ready:
                    raise _ProofFailure("same_opportunity_per_sample_projection_not_proven")
                sample_proofs[str(n)] = {"input_sha256": _sha(actual), "generator": "v0 + (v1-v0)*(n/8), binary64 NumPy operations",
                                          "exact_numerator": "8*I0 + n*(I1-I0), grid exponent e-3",
                                          "product_proof": product_proof, "final_proof": final_proof,
                                          "actual_sample_bytes_match_generator": True,
                                          "input_error": 0, "subtraction_error": 0, "product_error": 0,
                                          "final_coordinate_rounding_error": 0}
            self.stage_proof = {"common_endpoint_grid": common, "subtraction_proof": delta_proof,
                                "samples": sample_proofs, "certified_coordinate_rows": self.native.used.tolist(),
                                "rounding_error_bound_source_units": 0,
                                "scope": "affine separation theorem on the segment; exact lineage to the four supplied samples; no continuous triangle-validity claim"}
            self.valid = self.p0.valid & self.p1.valid
            for projection in self.sample_projections.values():
                self.valid &= projection.valid
            self.binding_sha256 = _hash_json({"v0": _sha(v0), "v1": _sha(v1), "native": self.native.sha256,
                                              "sample_hashes": {str(n): _sha(a) for n, a in self.samples.items()},
                                              "stage_proof": self.stage_proof})
            self.ready = True
        except _ProofFailure as error:
            self.fallback_reason = str(error)
        self.setup_wall_s, self.setup_cpu_s = time.perf_counter() - start, time.process_time() - cpu

    def select(self, idx, xyz):
        """Bind route_trial's candidate index to the exact frozen actual array once."""
        self.counts["select_calls"] += 1
        self.selected_index = int(idx)
        self.selected_error = None
        if not self.ready:
            self.selected_error = self.fallback_reason
        elif not 0 <= self.selected_index < len(self.numerators):
            self.selected_error = "selected_sample_index_not_frozen"
        else:
            sample = self.samples[self.numerators[self.selected_index]]
            actual = np.asarray(xyz)
            if actual.dtype != sample.dtype or actual.shape != sample.shape or actual.tobytes() != sample.tobytes():
                self.selected_error = "selected_actual_sample_lineage_mismatch"
        if self.selected_error:
            self.counts[self.selected_error] += 1
        return self

    def separate(self, i, j):
        self.counts["queries"] += 1
        reason = self.fallback_reason if not self.ready else self.selected_error
        if not reason:
            reason = self.p0._eligible(int(i), int(j)) or self.p1._eligible(int(i), int(j))
        if not reason and not (self.valid[int(i)] and self.valid[int(j)]):
            reason = "a_frozen_sample_triangle_is_not_exact_valid"
        if reason:
            self.counts[reason] += 1
            return SeparationDecision(False, reason, scope="affine_segment", binding_sha256=self.binding_sha256)
        i, j = int(i), int(j)
        ab0, ba0 = self.p0.lower[j] - self.p0.upper[i], self.p0.lower[i] - self.p0.upper[j]
        ab1, ba1 = self.p1.lower[j] - self.p1.upper[i], self.p1.lower[i] - self.p1.upper[j]
        ab, ba = (ab0 > 0) & (ab1 > 0), (ba0 > 0) & (ba1 > 0)
        axes = np.flatnonzero(ab | ba)
        if not len(axes):
            self.counts["no_same_direction_same_orientation_strict_endpoint_gap"] += 1
            return SeparationDecision(False, "no_same_direction_same_orientation_strict_endpoint_gap",
                                      scope="affine_segment", binding_sha256=self.binding_sha256)
        k = int(axes[0])
        orientation = "a_before_b" if ab[k] else "b_before_a"
        gaps = (int(ab0[k]), int(ab1[k])) if ab[k] else (int(ba0[k]), int(ba1[k]))
        self.counts["certificates"] += 1
        return SeparationDecision(True, "strict_same_direction_same_orientation_entire_segment", k,
                                  tuple(map(int, DIRECTIONS[k])), orientation, min(gaps), self.p0.grid_exponent,
                                  "affine_segment", self.binding_sha256, gaps)

    def report(self):
        return {"ready": self.ready, "fallback_reason": self.fallback_reason,
                "setup_wall_s": self.setup_wall_s, "setup_cpu_s": self.setup_cpu_s,
                "binding_sha256": self.binding_sha256, "stage_proof": self.stage_proof,
                "numerators": list(self.numerators), "denominator": self.denominator,
                "selected_index": self.selected_index, "selected_error": self.selected_error,
                "counters": dict(self.counts), "same_direction_and_orientation_required": True,
                "unqueried_continuous_triangle_validity": "not_certified; separation of affine point sets only",
                "failed_certificate_is_not_intersection": True}


def self_test():
    # A flat z=0 triangle and a translated flat triangle. Diagonal directions
    # (not an axis added after seeing geometry) can strictly separate these sets.
    a = np.array([[0, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float64)
    first = np.vstack([a, a + [3, 0, 0]])
    last = np.vstack([a + [0, .125, 0], a + [4, .125, 0]])
    faces = np.array([[0, 1, 2], [3, 4, 5]])
    keys = [(10, (0, 1, 2)), (20, (3, 4, 5))]
    table = FixedProjection(first, faces, native_keys=keys)
    assert len(DIRECTIONS) == 10 and table.ready and table.grid_proof["binary32_promotion_exact"]
    decision = table.separate(0, 1)
    assert decision.separated and decision.strict_gap_integer > 0
    segment = SegmentProjection(first, last, faces, native_keys=keys)
    assert segment.ready and segment.separate(0, 1).separated
    for idx, n in enumerate((1, 3, 5, 7)):
        sample = segment.samples[n]
        expected = first + (last - first) * (n / 8)
        assert sample.tobytes() == expected.tobytes()
        # An independent rational equality proves the actual /8 numerator rule.
        from fractions import Fraction
        for original, final, actual in zip(first.ravel(), last.ravel(), sample.ravel()):
            assert Fraction(float(actual)) == ((8 - n) * Fraction(float(original)) + n * Fraction(float(final))) / 8
        assert FixedProjection(sample, faces, native_keys=keys, require_binary32=False).separate(0, 1).separated
        segment.select(idx, sample)
        assert segment.separate(0, 1).separated
    broken = segment.samples[1].copy()
    broken[0, 0] = np.nextafter(broken[0, 0], np.inf)
    segment.select(0, broken)
    assert not segment.separate(0, 1).separated
    # Endpoint order swaps: both endpoints individually separate, middle coincides.
    swapped = np.vstack([first[3:], first[:3]])
    opposite = SegmentProjection(first, swapped, faces, native_keys=keys)
    assert opposite.ready and not opposite.separate(0, 1).separated
    assert np.array_equal((first[:3] + swapped[:3]) / 2, (first[3:] + swapped[3:]) / 2)
    assert FixedProjection(first, faces).separate(0, 1).separated
    assert FixedProjection(swapped, faces).separate(0, 1).separated
    # Closed boundary and same source ID never produce a strict certificate.
    contact = np.vstack([a, a])
    assert not FixedProjection(contact, faces).separate(0, 1).separated
    common_faces = np.array([[0, 1, 2], [0, 3, 4]])
    assert not FixedProjection(np.vstack([a, [[4, 0, 0], [4, 1, 0]]]), common_faces).separate(0, 1).separated
    # A genuine binary64 value that is not a binary32 promotion falls back by
    # default, but is exactly handled on an admissible /8 grid for sample mode.
    dyadic64 = first.copy()
    dyadic64[3:, 0] += 2 ** -25
    assert not FixedProjection(dyadic64, faces).ready
    assert FixedProjection(dyadic64, faces, require_binary32=False).separate(0, 1).separated
    wide = first.copy()
    wide[0, 0] = 2 ** -100
    assert not FixedProjection(wide, faces).ready
    invalid = first.copy()
    invalid[3:] = [[3, 0, 0], [3, 1, 0], [3, 2, 0]]
    assert not FixedProjection(invalid, faces).separate(0, 1).separated
    changed = [(10, (0, 1, 3)), (20, (2, 4, 5))]
    assert not SegmentProjection(first, last, faces, native_keys=keys,
                                 endpoint_native_keys=(keys, changed)).ready
    # Any explicit nonzero final-coordinate rounding defeats inheritance.
    samples = [first + (last - first) * (n / 8) for n in (1, 3, 5, 7)]
    samples[0] = samples[0].copy()
    samples[0][3, 0] = np.nextafter(samples[0][3, 0], np.inf)
    assert not SegmentProjection(first, last, faces, actual_samples=samples).ready
    # Shared grid may contain >53 significant integer bits; integer dots remain
    # exact and no floating dot-product exactness is claimed in that case.
    integer_wide = first.copy()
    integer_wide[0, 0] = 2 ** -54
    table64 = FixedProjection(integer_wide, faces, require_binary32=False)
    assert table64.ready and not table64.grid_proof["float64_dot_also_exact_from_width"]
    # Supply frozen exact flags: setup trusts that bound mask and does no repeated
    # per-pair degeneracy work, while an excluded native face stays fallback.
    flags = FixedProjection(first, faces, valid_triangles=[True, False])
    assert not flags.separate(0, 1).separated
    return {"status": "pass", "synthetic_only": True, "direction_count": 10,
            "checks": ["binary32 grid and width", "integer exact projections beyond 53 bits", "dyadic /8 exact rational lineage",
                       "same direction and same orientation", "reversed endpoints rejected", "boundary and common source ID",
                       "nonbinary32 and excessive width fallback", "degenerate/subdivision fallback", "actual sample byte binding",
                       "final coordinate perturbation rejects inheritance", "frozen exact validity flags"]}


if __name__ == "__main__":
    print(json.dumps(self_test(), ensure_ascii=False, allow_nan=False))
