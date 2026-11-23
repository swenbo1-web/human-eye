"""Isolated exact threshold A/R/P on the frozen e800667 triangle kernel.

No runner, asset reader, product admission change or nearest-point promise.
Preparation may admit the research mesh under its separate declared work limit;
every query retains the original exact kernel's work and narrow-pair budgets.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction as Q
import hashlib
import heapq
import importlib
import json
import math
from pathlib import Path
import sys
import time
import types


BLOCK_LIMIT = 32
PREPARATION_MAX_WORK = 32_000_000
KERNEL_BLOB = "e357a3b524cde950ee73d10df5f52e82903bfff1"


def _json(value):
    if isinstance(value, Q):
        return [value.numerator, value.denominator]
    if isinstance(value, dict):
        return {str(k): _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    if hasattr(value, "item"):
        return value.item()
    return value


def _digest(value):
    return hashlib.sha256(json.dumps(_json(value), sort_keys=True, separators=(",", ":"),
                                    allow_nan=False).encode()).hexdigest()


def _q(value):
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, bool):
        raise ValueError("boolean coordinate")
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return Q(*value)
    return Q(value)


def load_kernel(repository):
    """Read-only alias import, requiring the exact fixed kernel Git blob."""
    repository = Path(repository).resolve(strict=True)
    path = repository / "human_eye_plugin/surface_proximity.py"
    data = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    if blob != KERNEL_BLOB:
        raise ValueError("026 requires the unchanged e800667 exact kernel")
    alias = "_m6_026_kernel_" + hashlib.sha256(str(repository).encode()).hexdigest()[:16]
    if alias not in sys.modules:
        package = types.ModuleType(alias)
        package.__path__ = [str(repository / "human_eye_plugin")]
        sys.modules[alias] = package
    return importlib.import_module(alias + ".surface_proximity")


class PreparationBudget:
    def __init__(self, kernel, checkpoint):
        self.kernel, self.checkpoint = kernel, checkpoint
        self.counts = {"work_units": 0}

    def consume(self, amount, stage):
        self.checkpoint("surface_proximity_" + stage)
        if self.counts["work_units"] + amount > PREPARATION_MAX_WORK:
            raise self.kernel._DomainError("research_preparation_work_budget")
        self.counts["work_units"] += amount

    def tick(self, stage, amount=1):
        self.consume(amount, stage)
        self.counts[stage] = self.counts.get(stage, 0) + amount


@dataclass(frozen=True)
class Block:
    index: int
    rows: tuple
    node: tuple


@dataclass(frozen=True)
class Surface:
    source_key: object
    generation: object
    geometry_sha256: str
    certificate_key: str
    frame_key: str
    origin: tuple
    factor: int
    vertices_int: tuple
    faces: tuple
    native_rows: tuple
    triangles: tuple
    root: tuple
    blocks: tuple
    node_blocks: dict = field(repr=False, compare=False)
    representatives: dict = field(default_factory=dict, repr=False, compare=False)
    certificates: dict = field(default_factory=dict, repr=False, compare=False)
    certificate_refusals: dict = field(default_factory=dict, repr=False, compare=False)


class _View:
    def __init__(self, surface, offset, kernel):
        self.surface, self.offset, self.kernel = surface, offset, kernel
        self.nodes, self.triangles = {}, {}

    def node(self, node):
        if not any(self.offset):
            return node
        key = id(node)
        if key not in self.nodes:
            self.nodes[key] = (tuple(self.kernel._bounded(x + d) for x, d in zip(node[0], self.offset)),
                               tuple(self.kernel._bounded(x + d) for x, d in zip(node[1], self.offset)),
                               *node[2:])
        return self.nodes[key]

    def triangle(self, row):
        original = self.surface.triangles[row]
        if not any(self.offset):
            return original
        if row not in self.triangles:
            point = lambda p: tuple(self.kernel._bounded(x + d) for x, d in zip(p, self.offset))
            points, normal, squared, edges, bounds = original
            self.triangles[row] = (tuple(point(p) for p in points), normal, squared,
                tuple((point(a), point(b), delta, length) for a, b, delta, length in edges),
                tuple((self.kernel._bounded(lo + d), self.kernel._bounded(hi + d))
                      for (lo, hi), d in zip(bounds, self.offset)))
        return self.triangles[row]


class Engine:
    def __init__(self, kernel, coverage_factory=None):
        self.kernel, self.coverage_factory = kernel, coverage_factory
        self.surfaces = []
        self.preparation = None

    def prepare_sources(self, sources, *, frame_dyadics=(), checkpoint=lambda stage: None):
        """Copy immutable source order and build one common exact integer frame.

        Each source: vertices_world, faces, source_key, generation; native_rows is
        optional and may repeat. Dyadic query translations must fit this frame;
        include their components in frame_dyadics to freeze a sufficient factor.
        No world matrix is applied to these already-world-coordinate vertices.
        """
        kernel = self.kernel
        budget = PreparationBudget(kernel, checkpoint)
        started, cpu = time.perf_counter(), time.process_time()
        phases = {}
        def phase(name, begin, process):
            phases[name] = {"wall_s": time.perf_counter() - begin, "CPU_s": time.process_time() - process}
        before, process = time.perf_counter(), time.process_time()
        copied = []
        for source in sources:
            points = []
            for point in source["vertices_world"]:
                budget.tick("referenced_vertices")
                if len(point) != 3:
                    raise ValueError("world point must have three coordinates")
                values = tuple(kernel._bounded(_q(value)) for value in point)
                if any(x.denominator & (x.denominator - 1) for x in values):
                    raise ValueError("world source is not dyadic")
                points.append(values)
            faces = []
            for face in source["faces"]:
                budget.tick("validated_faces")
                row = tuple(int(x) for x in face)
                if len(row) != 3 or any(isinstance(x, bool) or int(x) != x for x in face) or any(not 0 <= x < len(points) for x in row):
                    raise ValueError("invalid original triangle indices")
                faces.append(row)
            if not faces:
                raise ValueError("empty source triangle surface")
            native = tuple(source.get("native_rows", range(len(faces))))
            if len(native) != len(faces):
                raise ValueError("native row binding length differs")
            copied.append((source["source_key"], source["generation"], tuple(points), tuple(faces), native))
        if not copied:
            raise ValueError("at least one source required")
        phase("source_copy_and_validation", before, process)
        before, process = time.perf_counter(), time.process_time()
        origin = copied[0][2][copied[0][3][0][0]]
        exponent = 0
        relatives = []
        for key, generation, points, faces, native in copied:
            local = tuple(kernel._sub(point, origin) for point in points)
            exponent = max(exponent, *(v.denominator.bit_length() - 1 for p in local for v in p))
            relatives.append(local)
        for value in frame_dyadics:
            value = _q(value)
            if value.denominator & (value.denominator - 1):
                raise ValueError("declared query frame increment is not dyadic")
            exponent = max(exponent, value.denominator.bit_length() - 1)
        factor = kernel._bounded(1 << exponent)
        frame_key = _digest((origin, factor))
        phase("common_integer_frame", before, process)
        surfaces = []
        before, process = time.perf_counter(), time.process_time()
        for (key, generation, points, faces, native), local in zip(copied, relatives):
            integers = tuple(tuple(kernel._bounded(v.numerator << (exponent - v.denominator.bit_length() + 1)) for v in p) for p in local)
            triangles = []
            for face in faces:
                budget.tick("prepared_triangles")
                triangle = tuple(integers[i] for i in face)
                normal = kernel._normal(triangle)
                if not any(normal):
                    a, b = min(triangle), max(triangle)
                    triangle = (a,) if a == b else (a, b)
                squared = kernel._dot(normal, normal)
                edge_rows = []
                for i in range(3 if squared else len(triangle) - 1):
                    a, b = triangle[i], triangle[(i + 1) % len(triangle)]
                    delta = kernel._sub(b, a)
                    edge_rows.append((a, b, delta, kernel._dot(delta, delta)))
                bounds = tuple((min(p[k] for p in triangle), max(p[k] for p in triangle)) for k in range(3))
                triangles.append((triangle, normal, squared, tuple(edge_rows), bounds))
            geometry_sha = _digest((points, faces, native))
            surfaces.append((key, generation, geometry_sha, integers, faces, native, tuple(triangles)))
        phase("native_triangle_prepare", before, process)
        before, process = time.perf_counter(), time.process_time()
        from_module = importlib.import_module(kernel.__package__ + ".surface_geometry")
        finished = []
        for key, generation, geometry_sha, integers, faces, native, triangles in surfaces:
            bounds = [(tuple(pair[0] for pair in row[4]), tuple(pair[1] for pair in row[4])) for row in triangles]
            root = from_module._bvh(bounds, budget)
            blocks, node_blocks = [], {}
            def rows_below(node):
                return tuple(node[3]) if node[3] is not None else rows_below(node[4]) + rows_below(node[5])
            def mark(node, block):
                node_blocks[id(node)] = block
                if node[3] is None:
                    mark(node[4], block)
                    mark(node[5], block)
            def partition(node):
                budget.tick("block_partition_nodes")
                if node[2] <= BLOCK_LIMIT:
                    block = Block(len(blocks), rows_below(node), node)
                    blocks.append(block)
                    mark(node, block)
                else:
                    partition(node[4])
                    partition(node[5])
            partition(root)
            certificate_key = _digest((key, generation, geometry_sha, frame_key))
            finished.append(Surface(key, generation, geometry_sha, certificate_key, frame_key, origin, factor,
                                    integers, faces, native, triangles, root, tuple(blocks), node_blocks))
        phase("shared_tree_and_block_partition", before, process)
        self.surfaces.extend(finished)
        self.preparation = {"status": "prepared", "world_matrix_applied": False,
            "research_admission_only": True, "preparation_work_limit": PREPARATION_MAX_WORK,
            "query_work_limit": kernel.MAX_WORK_UNITS, "query_narrow_pair_limit": kernel.MAX_NARROW_PHASE_PAIRS,
            "block_cutoff": BLOCK_LIMIT, "tree_leaf_size": 4, "origin": origin, "factor": factor,
            "frame_key": frame_key, "sources": [{"source_key": s.source_key, "generation": s.generation,
                "geometry_sha256": s.geometry_sha256, "vertices": len(s.vertices_int), "triangles": len(s.faces),
                "blocks": len(s.blocks)} for s in finished], "work": dict(budget.counts), "phases": phases,
            "wall_s": time.perf_counter() - started, "CPU_s": time.process_time() - cpu}
        return tuple(finished)

    def reset_lazy_caches(self):
        for surface in self.surfaces:
            surface.representatives.clear()
            surface.certificates.clear()
            surface.certificate_refusals.clear()

    def inspect_surface(self, surface, *, certificates=False):
        """Untimed provenance export; full certificate payloads are opt-in."""
        return {"source_key": surface.source_key, "generation": surface.generation,
            "geometry_sha256": surface.geometry_sha256, "certificate_key": surface.certificate_key,
            "frame_key": surface.frame_key, "origin": surface.origin, "factor": surface.factor,
            "blocks": [{"block": block.index, "rows": block.rows,
                "rows_sha256": _digest(block.rows), "representative_row": surface.representatives.get(block.index),
                "radius_units": None if block.index not in surface.certificates else surface.certificates[block.index].radius_units,
                "refusal": surface.certificate_refusals.get(block.index),
                **({"certificate": surface.certificates[block.index].to_dict()} if certificates and block.index in surface.certificates else {})}
                for block in surface.blocks]}

    def retained_summary(self, *, deep=False):
        """Retained Python graph size is separate from process RSS and query scratch."""
        unique = {id(surface): surface for surface in self.surfaces}
        result = {"surfaces": len(unique), "vertices": sum(len(s.vertices_int) for s in unique.values()),
            "triangles": sum(len(s.faces) for s in unique.values()), "blocks": sum(len(s.blocks) for s in unique.values()),
            "representatives": sum(len(s.representatives) for s in unique.values()),
            "certificates": sum(len(s.certificates) for s in unique.values()),
            "certificate_refusals": sum(len(s.certificate_refusals) for s in unique.values()),
            "complete_query_results_retained": 0, "memory_scope": "engine retained Python object graph; excludes interpreter/kernel/RSS and ephemeral query views"}
        if deep:
            seen = set()
            def size(value):
                if id(value) in seen:
                    return 0
                seen.add(id(value))
                total = sys.getsizeof(value)
                if isinstance(value, dict):
                    total += sum(size(k) + size(v) for k, v in value.items())
                elif isinstance(value, (tuple, list, set, frozenset)):
                    total += sum(size(item) for item in value)
                elif hasattr(value, "__dict__"):
                    total += size(vars(value))
                return total
            result["retained_python_bytes"] = size(tuple(unique.values()))
            result["distinct_python_objects"] = len(seen)
        return result

    def _representative(self, surface, block, budget):
        if block.index in surface.representatives:
            budget.counts["representative_cache_hits"] = budget.counts.get("representative_cache_hits", 0) + 1
            return surface.representatives[block.index]
        best = None
        for row in block.rows:
            budget.tick("representative_row_tests")
            # Compare squared centroid-to-AABB-center distances with denominator36.
            points = tuple(surface.vertices_int[i] for i in surface.faces[row])
            deltas = [2 * sum(p[k] for p in points) - 3 * (block.node[0][k] + block.node[1][k]) for k in range(3)]
            value = self.kernel._scratch(sum(x * x for x in deltas))
            candidate = (value, row)
            if best is None or candidate < best:
                best = candidate
        surface.representatives[block.index] = best[1]
        return best[1]

    def _certificate(self, surface, block, representative, budget):
        key = block.index
        if key in surface.certificates:
            certificate = surface.certificates[key]
            if not certificate.matches(surface.certificate_key, surface.generation, block.rows, representative):
                del surface.certificates[key]
                budget.counts["certificate_invalidations"] = budget.counts.get("certificate_invalidations", 0) + 1
            else:
                budget.counts["certificate_cache_hits"] = budget.counts.get("certificate_cache_hits", 0) + 1
                return certificate
        if key in surface.certificate_refusals or self.coverage_factory is None:
            return None
        # Current certificate charges n source triangles and <=3n distinct
        # vertices. Do not spend a partial construction at a near-exhausted
        # original query budget; the same exact traversal remains available.
        if budget.counts["work_units"] + 4 * len(block.rows) > self.kernel.MAX_WORK_UNITS:
            budget.counts["certificate_budget_deferrals"] = budget.counts.get("certificate_budget_deferrals", 0) + 1
            return None
        triangles = [tuple(surface.vertices_int[i] for i in surface.faces[row]) for row in block.rows]
        rep_triangle = tuple(surface.vertices_int[i] for i in surface.faces[representative])
        try:
            certificate = self.coverage_factory(triangles, rep_triangle, source_key=surface.certificate_key,
                generation=surface.generation, block_rows=block.rows, representative_row=representative, budget=budget)
            if (not certificate.matches(surface.certificate_key, surface.generation, block.rows, representative)
                    or type(certificate.radius_units) is not int or certificate.radius_units < 0):
                raise ValueError("certificate binding or outward radius invalid")
        except self.kernel._DomainError:
            raise
        except ValueError as exc:
            surface.certificate_refusals[key] = str(exc)
            budget.counts["certificate_refusals"] = budget.counts.get("certificate_refusals", 0) + 1
            return None
        surface.certificates[key] = certificate
        budget.counts["certificates_built"] = budget.counts.get("certificates_built", 0) + 1
        return certificate

    @staticmethod
    def _aabb_at_least(left, right, bound):
        # Integer L²>=n/d iff L²>=ceil(n/d); guarded squares use original-sized integers.
        remaining = (bound[0] + bound[1] - 1) // bound[1]
        if remaining <= 0:
            return True
        for (lo, hi), (other_lo, other_hi) in zip(left, right):
            gap = max(lo - other_hi, other_lo - hi, 0)
            if gap > math.isqrt(remaining - 1):
                return True
            remaining -= gap * gap
        return False

    def _plane_at_least(self, distances, normal_squared, bound):
        if not normal_squared or not distances or not (
                all(v > 0 for v in distances) or all(v < 0 for v in distances)):
            return False
        product = self.kernel._scratch(bound[0] * normal_squared)
        return min(abs(v) for v in distances) > math.isqrt((product - 1) // bound[1])

    def _plane_bounds(self, left, right, bound, budget):
        if not left[2] or not right[2]:
            return False, None
        da = self.kernel._plane_distances(right[0], left[0][0], left[1], budget)
        budget.tick("plane_bound_tests")
        if self._plane_at_least(da, left[2], bound):
            return True, (da, None)
        db = self.kernel._plane_distances(left[0], right[0][0], right[1], budget)
        budget.tick("plane_bound_tests")
        return self._plane_at_least(db, right[2], bound), (da, db)

    def query(self, left, right, tau, mode="A", *, translation=(0, 0, 0), checkpoint=lambda stage: None,
              diagnostics=False):
        """Decide surface distance>=tau; second surface receives exact translation.

        A/R/P never cache complete query answers. A native BELOW witness is
        published only from a genuine kernel descriptor, never the threshold.
        All UNKNOWN budget exits retain original consumed-work counters.
        """
        if mode not in ("A", "R", "P"):
            raise ValueError("mode must be A/R/P")
        kernel = self.kernel
        started, cpu = time.perf_counter(), time.process_time()
        budget = kernel._Work(checkpoint, {})
        phases = {key: {"wall_s": 0.0, "CPU_s": 0.0, "calls": 0} for key in
                  ("representative_selection", "coverage", "queue", "narrow_phase", "publication")}
        result = {"status": "UNKNOWN", "mode": mode, "reason": None, "witness": None,
                  "scope": "unsigned_triangle_surface_distance_threshold_only", "result_cache_hit": False,
                  "timing_semantics": "queue is inclusive of nested selection, coverage and narrow phases; do not sum nested spans",
                  "work": budget.counts, "phases": phases, "source_bindings": [
                      {"source_key": s.source_key, "generation": s.generation, "geometry_sha256": s.geometry_sha256,
                       "frame_key": s.frame_key} for s in (left, right)]}
        queue_start = queue_cpu = None
        if diagnostics:
            result["coverage_proofs"] = []
        def timed(name, function, *args):
            wall, process = time.perf_counter(), time.process_time()
            try:
                return function(*args)
            finally:
                phases[name]["wall_s"] += time.perf_counter() - wall
                phases[name]["CPU_s"] += time.process_time() - process
                phases[name]["calls"] += 1
        try:
            checkpoint("surface_proximity_admission")
            tau = _q(tau)
            if tau <= 0:
                raise ValueError("positive threshold required")
            if left.frame_key != right.frame_key or left.factor != right.factor or left.origin != right.origin:
                raise ValueError("sources do not share an exact frozen frame")
            offset_q = tuple(_q(x) * left.factor for x in translation)
            if len(offset_q) != 3 or any(x.denominator != 1 for x in offset_q):
                raise ValueError("translation is not exact in the frozen dyadic frame")
            offset = tuple(kernel._bounded(x.numerator) for x in offset_q)
            bound_q = kernel._bounded((tau * left.factor) ** 2)
            bound = (bound_q.numerator, bound_q.denominator, None)
            views = (_View(left, (0, 0, 0), kernel), _View(right, offset, kernel))
            result.update(threshold=tau, translation=tuple(_q(x) for x in translation), integer_factor=left.factor)
            tested_pairs = {}
            seeded_blocks = set()
            def below(candidate):
                return candidate is not None and candidate[0] * bound[1] < bound[0] * candidate[1]
            def narrow(i, j, full=False, planes=None):
                key = (i, j)
                if key in tested_pairs:
                    value = tested_pairs[key]
                    if value[0] or not full:
                        budget.counts["native_pair_cache_hits"] = budget.counts.get("native_pair_cache_hits", 0) + 1
                        return value[1]
                a, b = views[0].triangle(i), views[1].triangle(j)
                candidate = timed("narrow_phase", kernel._nearest_pair, a, b, None if full else bound, budget, planes)
                tested_pairs[key] = (full or below(candidate), candidate)
                return candidate
            def witness(i, j, candidate):
                checkpoint("surface_proximity_publish")
                begin, process = time.perf_counter(), time.process_time()
                pa, pb = kernel._witness(candidate[2])
                points = tuple(tuple(kernel._bounded(origin + Q(value, left.factor)) for origin, value in zip(left.origin, p)) for p in (pa, pb))
                answer = {"left_input_row": i, "right_input_row": j,
                          "left_native_row": _json(left.native_rows[i]), "right_native_row": _json(right.native_rows[j]),
                          "squared_distance_world": Q(candidate[0], candidate[1] * left.factor * left.factor),
                          "points_world": points, "strictly_below_threshold": True}
                phases["publication"]["wall_s"] += time.perf_counter() - begin
                phases["publication"]["CPU_s"] += time.process_time() - process
                phases["publication"]["calls"] += 1
                result.update(status="BELOW", witness=answer)
            def proxy_or_seed(node_a, node_b):
                block_a = left.node_blocks.get(id(node_a))
                block_b = right.node_blocks.get(id(node_b))
                if block_a is None or block_b is None:
                    return False
                pair = (block_a.index, block_b.index)
                if pair in seeded_blocks:
                    return False
                seeded_blocks.add(pair)
                i = timed("representative_selection", self._representative, left, block_a, budget)
                j = timed("representative_selection", self._representative, right, block_b, budget)
                budget.tick("representative_pair_tests")
                candidate = narrow(i, j, mode == "P")
                if below(candidate):
                    witness(i, j, candidate)
                    return True
                if mode == "R":
                    return False
                ca = timed("coverage", self._certificate, left, block_a, i, budget)
                cb = timed("coverage", self._certificate, right, block_b, j, budget)
                if ca is None and cb is None:
                    budget.counts["exact_fallback_block_pairs"] = budget.counts.get("exact_fallback_block_pairs", 0) + 1
                    return False
                # An unproxied side is its complete native block, not one sample.
                rows_a = (i,) if ca is not None else block_a.rows
                rows_b = (j,) if cb is not None else block_b.rows
                radius = (0 if ca is None else ca.radius_units) + (0 if cb is None else cb.radius_units)
                required_q = (tau * left.factor + radius) ** 2
                required = (required_q.numerator, required_q.denominator)
                minimum = None
                for a in rows_a:
                    for b in rows_b:
                        distance = candidate if (a, b) == (i, j) else narrow(a, b, True)
                        if below(distance):
                            witness(a, b, distance)
                            return True
                        budget.tick("coverage_bound_tests")
                        if distance[0] * required[1] < required[0] * distance[1]:
                            budget.counts["exact_fallback_block_pairs"] = budget.counts.get("exact_fallback_block_pairs", 0) + 1
                            return False
                        if diagnostics:
                            value = Q(distance[0], distance[1])
                            minimum = value if minimum is None else min(minimum, value)
                budget.counts["coverage_pruned_node_pairs"] = budget.counts.get("coverage_pruned_node_pairs", 0) + 1
                budget.counts["coverage_pruned_native_pairs"] = budget.counts.get("coverage_pruned_native_pairs", 0) + node_a[2] * node_b[2]
                if diagnostics:
                    result["coverage_proofs"].append({"left_block": block_a.index, "right_block": block_b.index,
                        "left_rows": block_a.rows, "right_rows": block_b.rows,
                        "left_certificate_key": left.certificate_key, "right_certificate_key": right.certificate_key,
                        "left_representative_row": i, "right_representative_row": j,
                        "left_radius_units": None if ca is None else ca.radius_units,
                        "right_radius_units": None if cb is None else cb.radius_units,
                        "unproxied_left_rows": block_a.rows if ca is None else (),
                        "unproxied_right_rows": block_b.rows if cb is None else (),
                        "exact_minimum_representative_squared_units": minimum,
                        "required_squared_units": required_q,
                        "covered_native_pairs": node_a[2] * node_b[2]})
                return True
            def leaf_pair(i, j):
                budget.tick("leaf_pair_visits")
                budget.counts["triangle_pairs"] += 1
                a, b = views[0].triangle(i), views[1].triangle(j)
                budget.tick("aabb_bound_tests")
                if self._aabb_at_least(a[4], b[4], bound):
                    budget.counts["aabb_pruned_pairs"] += 1
                    return False
                pruned, planes = self._plane_bounds(a, b, bound, budget)
                if pruned:
                    budget.counts["plane_pruned_pairs"] += 1
                    return False
                candidate = narrow(i, j, False, planes)
                if below(candidate):
                    witness(i, j, candidate)
                    return True
                return False
            queue_start, queue_cpu = time.perf_counter(), time.process_time()
            if len(left.faces) * len(right.faces) <= kernel.LINEAR_PAIR_LIMIT:
                result["path"] = "linear"
                va, vb = views[0].node(left.root), views[1].node(right.root)
                budget.tick("aabb_bound_tests")
                if self._aabb_at_least(zip(va[0], va[1]), zip(vb[0], vb[1]), bound):
                    budget.counts["subtree_pruned_pairs"] += left.root[2] * right.root[2]
                elif mode != "A" and proxy_or_seed(left.root, right.root):
                    if result["status"] == "BELOW":
                        return result
                else:
                    for i in range(len(left.faces)):
                        for j in range(len(right.faces)):
                            checkpoint("surface_proximity_pair")
                            if leaf_pair(i, j):
                                return result
            else:
                result["path"] = "dual_tree"
                root_a, root_b = views[0].node(left.root), views[1].node(right.root)
                largest_span = max(max(a, b) - min(c, d) for a, b, c, d in zip(root_a[1], root_b[1], root_a[0], root_b[0]))
                shift = max(0, largest_span.bit_length() - (kernel.MAX_BITS - 1))
                pending, serial = [], 0
                def push(a, b):
                    nonlocal serial
                    priority = kernel._queue_distance(views[0].node(a), views[1].node(b), shift, budget)
                    budget.tick("queue_pushes")
                    heapq.heappush(pending, (priority, serial, a, b))
                    serial += 1
                push(left.root, right.root)
                while pending:
                    budget.tick("node_pair_visits")
                    _, _, a, b = heapq.heappop(pending)
                    va, vb = views[0].node(a), views[1].node(b)
                    budget.tick("aabb_bound_tests")
                    if self._aabb_at_least(zip(va[0], va[1]), zip(vb[0], vb[1]), bound):
                        budget.counts["subtree_pruned_pairs"] += a[2] * b[2]
                        continue
                    if mode != "A" and proxy_or_seed(a, b):
                        if result["status"] == "BELOW":
                            return result
                        continue
                    if a[3] is not None and b[3] is not None:
                        for i in a[3]:
                            for j in b[3]:
                                if leaf_pair(i, j):
                                    return result
                    elif b[3] is not None or a[3] is None and a[2] >= b[2]:
                        push(a[4], b)
                        push(a[5], b)
                    else:
                        push(a, b[4])
                        push(a, b[5])
            checkpoint("surface_proximity_publish")
            result.update(status="PASS", reason=None)
            return result
        except kernel._DomainError as exc:
            result.update(status="UNKNOWN", reason=str(exc))
            return result
        except ValueError as exc:
            result.update(status="UNKNOWN", reason=str(exc))
            return result
        finally:
            if queue_start is not None:
                phases["queue"]["wall_s"] = time.perf_counter() - queue_start
                phases["queue"]["CPU_s"] = time.process_time() - queue_cpu
                phases["queue"]["calls"] = 1
            result["wall_s"] = time.perf_counter() - started
            result["CPU_s"] = time.process_time() - cpu
            result["retained_cache_counts"] = [{"representatives": len(s.representatives),
                "certificates": len(s.certificates), "certificate_refusals": len(s.certificate_refusals)} for s in (left, right)]
