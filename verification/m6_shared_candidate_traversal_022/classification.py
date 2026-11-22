"""Exact native-pair classification shared fairly by 022 A/B/C traversal.

Only candidate-local actual binary64 triangle geometry enters a predicate. The
cache binds both native identities, both exact geometry byte strings, source and
predicate context. Candidate names, triangle rows and weight support are not keys.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any, Mapping

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
PREDICATE_021_PATH = ROOT / "verification/m6_finch_skin_attribution_021/evaluate.py"
_spec = importlib.util.spec_from_file_location("_traversal022_frozen021", PREDICATE_021_PATH)
PREDICATE_021 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(PREDICATE_021)
KERNEL, SURFACE = PREDICATE_021.KERNEL, PREDICATE_021.SURFACE
EXTRA = frozenset(("boundary_contact", "coplanar_overlap", "transverse_crossing"))
CLASSES = EXTRA | {"empty", "legal_shared_simplex", "unknown"}
SOURCE_SHA = hashlib.sha256(PREDICATE_021_PATH.read_bytes()).hexdigest()
PREDICATE_SHA = hashlib.sha256((ROOT / "human_eye_plugin/surface_geometry.py").read_bytes()).hexdigest()


def _encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


class NativeTriangles:
    """Reusable frozen slot/native identity, with geometry deliberately absent."""
    def __init__(self, faces, source_ids, native_polygon_ids, *, source_identity, predicate_context):
        faces, ids, polygons = map(np.asarray, (faces, source_ids, native_polygon_ids))
        if faces.ndim != 2 or faces.shape[1] != 3 or not np.issubdtype(faces.dtype, np.integer):
            raise ValueError("native integer triangle rows required")
        if ids.ndim != 1 or not np.issubdtype(ids.dtype, np.integer) or len(np.unique(ids)) != len(ids):
            raise ValueError("unique original source vertex IDs required")
        if polygons.shape != (len(faces),) or not np.issubdtype(polygons.dtype, np.integer):
            raise ValueError("one original native polygon ID per triangle required")
        if faces.size and (faces.min() < 0 or faces.max() >= len(ids)):
            raise ValueError("triangle outside native vertex rows")
        if not source_identity or not predicate_context:
            raise ValueError("explicit nonempty source identity and predicate context required")
        self.faces = np.array(faces, dtype=np.int64, copy=True)
        self.source_ids = np.array(ids, dtype=np.int64, copy=True)
        self.native_polygon_ids = np.array(polygons, dtype=np.int64, copy=True)
        order = np.argsort(self.source_ids[self.faces], axis=1, kind="stable")
        self.canonical_vertex_rows = np.take_along_axis(self.faces, order, axis=1)
        self.keys = tuple((int(p), tuple(int(x) for x in self.source_ids[tri]))
                          for p, tri in zip(self.native_polygon_ids, self.canonical_vertex_rows))
        counts = Counter(self.keys)
        self.unique = tuple(counts[key] == 1 for key in self.keys)
        self.repeated_vertex = tuple(len(set(key[1])) != 3 for key in self.keys)
        self.context = {"source_identity": source_identity, "predicate_context": predicate_context,
                        "frozen_021_adapter_sha256": SOURCE_SHA, "exact_predicate_sha256": PREDICATE_SHA,
                        "numeric_rule": "actual_binary64_dyadic_zero_tolerance",
                        "adjacency_rule": "legal_shared_native_source_simplex_only",
                        "classification_protocol": "native-pair-022-v1"}
        self.context_sha256 = hashlib.sha256(_encoded(self.context)).hexdigest()
        for array in (self.faces, self.source_ids, self.native_polygon_ids, self.canonical_vertex_rows):
            array.flags.writeable = False


class SharedExactCache:
    """One exact pair-key dictionary; reusable equally by strong B and C."""
    def __init__(self):
        self.results = {}
        self.counts = Counter()

    def snapshot(self):
        names = ("requests", "hits", "misses", "exact_predicate_calls", "exact_coordinate_conversions")
        return {**{name: int(self.counts[name]) for name in names}, "entries": len(self.results)}


class _Work:
    def __init__(self):
        self.counts = Counter()

    def consume(self, amount, stage):
        self.counts[stage] += amount


class PairClassifier:
    def __init__(self, vertices_f64, native_or_faces, source_ids=None, native_polygon_ids=None, *,
                 source_identity=None, predicate_context=None, cache=None, copy_geometry=True):
        self.native = native_or_faces if isinstance(native_or_faces, NativeTriangles) else NativeTriangles(
            native_or_faces, source_ids, native_polygon_ids, source_identity=source_identity,
            predicate_context=predicate_context)
        array = np.asarray(vertices_f64)
        if array.dtype != np.dtype("float64") or array.shape != (len(self.native.source_ids), 3):
            raise ValueError("actual float64 geometry (native vertex count,3) required; no precision reduction")
        if copy_geometry:
            self.vertices = np.array(array, copy=True, order="C")
            self.vertices.flags.writeable = False
        else:
            if array.flags.writeable:
                raise ValueError("zero-copy geometry must already be read-only for the classifier lifetime")
            # A read-only view is a caller-owned immutable-lifetime contract.
            self.vertices = array
        self.cache = cache if cache is not None else SharedExactCache()
        self.geometry = {}
        self.counts = Counter()

    def stats(self):
        return {"requests": int(self.counts["requests"]),
                "triangle_geometry_materializations": int(self.counts["triangle_geometry_materializations"]),
                "triangle_geometry_bytes": 72 * len(self.geometry), "cache": self.cache.snapshot()}

    def _geometry(self, row):
        if row not in self.geometry:
            xyz = np.ascontiguousarray(self.vertices[self.native.canonical_vertex_rows[row]], dtype=np.float64)
            raw = xyz.tobytes()
            self.geometry[row] = (xyz, raw, hashlib.sha256(raw).hexdigest())
            self.counts["triangle_geometry_materializations"] += 1
        return self.geometry[row]

    def _unknown(self, i, j, reason, geometries=None):
        a, b = sorted((i, j), key=lambda row: self.native.keys[row])
        hashes = None if geometries is None else tuple(geometries[row][2] for row in (a, b))
        return {"classification": "unknown", "extra_intersection": None, "proper_transverse_crossing": None,
                "dimension": None, "relation": None, "pair_native_keys": (self.native.keys[a], self.native.keys[b]),
                "shared_source_vertex_ids": tuple(sorted(set(self.native.keys[a][1]) & set(self.native.keys[b][1]))),
                "witness_exact_source_units": (), "pair_geometry_sha256": hashes,
                "context_sha256": self.native.context_sha256, "unknown_reason": reason}

    def classify(self, face_a, face_b):
        i, j = int(face_a), int(face_b)
        self.counts["requests"] += 1
        if i == j or min(i, j) < 0 or max(i, j) >= len(self.native.faces):
            raise ValueError("two distinct original triangle slots required")
        if not (self.native.unique[i] and self.native.unique[j]):
            return self._unknown(i, j, "ambiguous_duplicate_native_polygon_source_tuple")
        if self.native.repeated_vertex[i] or self.native.repeated_vertex[j]:
            return self._unknown(i, j, "repeated_native_source_vertex_in_triangle")
        i, j = sorted((i, j), key=lambda row: self.native.keys[row])
        one, two = self._geometry(i), self._geometry(j)
        # Cached triangle key and 72-byte actual geometry are reused; no full-scene
        # hashing, source remapping or candidate mixed endpoints inside this path.
        key = (self.native.context_sha256, self.native.keys[i], one[1], self.native.keys[j], two[1])
        self.cache.counts["requests"] += 1
        if key in self.cache.results:
            self.cache.counts["hits"] += 1
            return dict(self.cache.results[key])
        self.cache.counts["misses"] += 1
        geometries = {i: one, j: two}
        if not np.isfinite(one[0]).all() or not np.isfinite(two[0]).all():
            result = self._unknown(i, j, "nonfinite_triangle_geometry", geometries)
        else:
            try:
                values = one[0].tolist() + two[0].tolist()
                factor = KERNEL.common_factor(values, [])
                converted = tuple(KERNEL.integer_point(point, factor) for point in values)
                self.cache.counts["exact_coordinate_conversions"] += 18
                a, b = converted[:3], converted[3:]
                if not any(SURFACE.normal(a)) or not any(SURFACE.normal(b)):
                    result = self._unknown(i, j, "exact_degenerate_triangle", geometries)
                else:
                    work = _Work()
                    self.cache.counts["exact_predicate_calls"] += 1
                    witness = SURFACE.intersection(a, b, work)
                    shared = tuple(sorted(set(self.native.keys[i][1]) & set(self.native.keys[j][1])))
                    vertex_map = dict(zip(self.native.keys[i][1] + self.native.keys[j][1], converted))
                    legal = bool(witness and SURFACE.legal_simplex(witness, shared, vertex_map))
                    dimension = SURFACE.dimension(witness) if witness else None
                    relation = SURFACE.relation(witness, a, b) if witness else None
                    classification = "legal_shared_simplex" if legal else relation if witness else "empty"
                    normalized = tuple(sorted(set(tuple(Fraction(x) / factor for x in point) for point in witness)))
                    result = {"classification": classification, "extra_intersection": classification in EXTRA,
                              "proper_transverse_crossing": classification == "transverse_crossing",
                              "dimension": dimension, "relation": relation,
                              "pair_native_keys": (self.native.keys[i], self.native.keys[j]),
                              "shared_source_vertex_ids": shared,
                              "witness_exact_source_units": tuple(tuple(str(x) for x in point) for point in normalized),
                              "pair_geometry_sha256": (one[2], two[2]),
                              "context_sha256": self.native.context_sha256, "unknown_reason": None}
            except ValueError as error:
                if str(error) != "coordinate_bit_budget":
                    raise
                result = self._unknown(i, j, "coordinate_bit_budget", geometries)
        # All nested result values are immutable tuples/scalars. Returning a new
        # top-level dictionary prevents a consumer changing shared cached labels.
        self.cache.results[key] = dict(result)
        return dict(result)

    def classify_many(self, pairs):
        result = {}
        for a, b in pairs:
            pair = tuple(sorted((int(a), int(b))))
            if pair in result:
                raise ValueError("duplicate unordered input pair")
            result[pair] = self.classify(*pair)
        return result


def _freeze(value):
    return tuple(_freeze(x) for x in value) if isinstance(value, (tuple, list)) else value


def normalized_contacts(rows):
    """Native-keyed complete nonempty/unknown records, independent of slot order."""
    values = rows.values() if isinstance(rows, Mapping) else rows
    result = {}
    for row in values:
        if row["classification"] not in CLASSES:
            raise ValueError("unrecognized exact classification")
        key = _freeze(row["pair_native_keys"])
        if key in result and result[key] != row:
            raise ValueError("inconsistent duplicate native pair record")
        if row["classification"] != "empty":
            result[key] = row
    return result


def compare_classifications(before_map, after_map, *, stable_pair_domain_size,
                            total_pair_domain_size=None, before_complete=True, after_complete=True,
                            outside_unknown_count=0):
    """Compare complete stable-scope maps; omitted pairs are empty only if complete.

    Map keys may be (stable slot i,j); records carry authoritative native pair keys.
    ``outside_unknown_count`` counts excluded pair obligations, not excluded faces.
    At least one positive verified new transverse is sufficient to fail even when
    the remaining task domain is unknown. No unknown face supports whole-task pass.
    """
    stable = int(stable_pair_domain_size)
    declared_outside = int(outside_unknown_count)
    total = stable + declared_outside if total_pair_domain_size is None else int(total_pair_domain_size)
    outside = max(declared_outside, total - stable)
    if stable < 0 or total < stable or declared_outside < 0 or outside > total - stable:
        raise ValueError("invalid stable/whole pair denominators")
    # A local slot must never silently denote a different native pair.
    if isinstance(before_map, Mapping) and isinstance(after_map, Mapping):
        for slot in set(before_map) & set(after_map):
            if _freeze(before_map[slot]["pair_native_keys"]) != _freeze(after_map[slot]["pair_native_keys"]):
                raise ValueError("same slot pair has different native identity; map stable native pairs first")
            if before_map[slot]["context_sha256"] != after_map[slot]["context_sha256"]:
                raise ValueError("source or predicate context changed across pair comparison")
    before, after = normalized_contacts(before_map), normalized_contacts(after_map)
    contexts = {row["context_sha256"] for row in (*before.values(), *after.values())}
    if len(contexts) > 1:
        raise ValueError("complete stable comparison contains different source/predicate contexts")
    pairs = sorted(set(before) | set(after))
    if len(pairs) > stable:
        raise ValueError("observed classified native pair count exceeds declared stable domain")

    def state(mapping, pair, complete):
        return mapping[pair]["classification"] if pair in mapping else "empty" if complete else "unknown"

    buckets = {name: [] for name in ("new_extra", "resolved_extra", "retained_extra", "new_transverse",
                                    "resolved_transverse", "retained_transverse", "boundary_before", "boundary_after",
                                    "relation_changes", "unknown")}
    for pair in pairs:
        old, new = state(before, pair, before_complete), state(after, pair, after_complete)
        record = {"pair_native_keys": pair, "before_classification": old, "after_classification": new,
                  "before": before.get(pair), "after": after.get(pair)}
        if old == "boundary_contact":
            buckets["boundary_before"].append(record)
        if new == "boundary_contact":
            buckets["boundary_after"].append(record)
        if old == "unknown" or new == "unknown":
            buckets["unknown"].append(record)
            continue
        for suffix, predicate in (("extra", lambda c: c in EXTRA), ("transverse", lambda c: c == "transverse_crossing")):
            first, last = predicate(old), predicate(new)
            if first and last:
                buckets["retained_" + suffix].append(record)
            elif last:
                buckets["new_" + suffix].append(record)
            elif first:
                buckets["resolved_" + suffix].append(record)
        if old != new:
            buckets["relation_changes"].append(record)
    complete = bool(before_complete and after_complete and not buckets["unknown"])
    whole_complete = complete and outside == 0 and stable > 0
    verdict = "fail" if buckets["new_transverse"] else "pass" if whole_complete else "unknown"
    return {"status": verdict, "verdict": verdict, "complete_stable_scope": complete,
            "complete_whole_task_scope": whole_complete, "stable_pair_domain_size": stable,
            "before_stable_scope_complete": bool(before_complete), "after_stable_scope_complete": bool(after_complete),
            "source_context_sha256": next(iter(contexts)) if contexts else None,
            "total_pair_domain_size": total, "outside_unknown_pair_count": outside,
            "zero_stable_domain_does_not_establish_pass": stable == 0,
            "known_new_transverse_witness_sufficient_to_fail": bool(buckets["new_transverse"]),
            "no_new_transverse": False if buckets["new_transverse"] else True if whole_complete else None,
            "no_new_extra_intersection": False if buckets["new_extra"] else True if whole_complete else None,
            **{name: rows for name, rows in buckets.items()},
            "counts": {name: len(rows) for name, rows in buckets.items()},
            "omitted_pair_rule": "exact empty only for complete declared stable scope; external obligations remain unknown",
            "semantic_damage_or_artistic_acceptance": "not_inferred"}


def serializable_pair_map(rows):
    return [{"slot_pair": list(pair), **record} for pair, record in sorted(rows.items())]
