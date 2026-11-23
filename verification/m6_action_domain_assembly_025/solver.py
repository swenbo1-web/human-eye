"""Exact eager, ordered-witness and terminal-only translation candidates for 025.

The boundary arrangement and reciprocal-time shadow construction follow the
frozen 5a03d1446bf0de21a03ea40a6530a28b65813b50 research implementation.
Inputs are source-bound exact world bounds from the separately verified native
geometry binder. No oracle, expected optimum or known active boundary is used.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from fractions import Fraction as Q
import hashlib
import heapq
from itertools import combinations, product
import json
import math
import os
from pathlib import Path
import statistics
import time


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private" / "solver"
ORDERS = ("ALE", "LEA", "EAL", "AEL", "ELA", "LAE")
TASK = {"domain": ((Q(-101, 100), Q(0)), (Q(-26, 100), Q(0))),
        "preferred": (Q(-1), Q(-1, 4)), "start": (Q(0), Q(0)), "gap": Q(1, 1024)}
RAY_DIRECTIONS = tuple(p for p in product((-1, 0, 1), repeat=2) if any(p))


def rational(value):
    if isinstance(value, Q):
        return value
    if isinstance(value, dict) and set(value) == {"numerator", "denominator"}:
        return Q(value["numerator"], value["denominator"])
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return Q(*value)
    if isinstance(value, bool):
        raise ValueError("boolean is not a coordinate")
    return Q(value)


def jsonable(value):
    if isinstance(value, Q):
        return {"numerator": value.numerator, "denominator": value.denominator}
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    return value


def encoded(value):
    return json.dumps(jsonable(value), sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf8")


def artifact(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def dot(a, b):
    return sum((x * y for x, y in zip(a, b, strict=True)), Q(0))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def along(a, direction, t):
    return tuple(x + t * y for x, y in zip(a, direction, strict=True))


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def objective(point, target):
    delta = sub(point, target)
    return dot(delta, delta)


def forbidden(planes, point):
    return all(a * point[0] + b * point[1] < c for a, b, c in planes)


def path_interval(planes, start, end):
    """Intersection of the original strict slabs with the closed travel [0,1]."""
    low, high = Q(0), Q(1)
    low_open = high_open = False
    for a, b, c in planes:
        initial = a * start[0] + b * start[1]
        slope = a * (end[0] - start[0]) + b * (end[1] - start[1])
        if slope == 0:
            if initial >= c:
                return None
            continue
        cut = (c - initial) / slope
        if slope > 0:
            if cut < high:
                high, high_open = cut, True
            elif cut == high:
                high_open = True
        else:
            if cut > low:
                low, low_open = cut, True
            elif cut == low:
                low_open = True
        if low >= high:
            return None
    return {"lower": low, "upper": high,
            "lower_included": not low_open, "upper_included": not high_open,
            "interpretation": "travel fraction in original open clearance-forbidden slabs"}


def shadow_planes(planes, start):
    """Eliminate reciprocal travel fraction >=1 using exact strict inequalities."""
    lower, upper, result = [], [], []
    for a, b, c in planes:
        axis = (a, b)
        slack = c - dot(axis, start)
        if slack > 0:
            lower.append((axis, slack))
        elif slack < 0:
            upper.append((axis, slack))
            result.append((a, b, c))
        else:
            result.append((a, b, c))
    for (a, ca), (b, cb) in product(lower, upper):
        axis = tuple(ca * y - cb * x for x, y in zip(a, b, strict=True))
        result.append((*axis, dot(axis, start)))
    return tuple(dict.fromkeys(result))


def corners(rect):
    x0, y0, x1, y1 = rect
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def edges(vertices):
    return [(a, b) for a, b in zip(vertices, vertices[1:] + vertices[:1], strict=True) if a != b]


def clamp(rect, point):
    return tuple(min(rect[k + 2], max(rect[k], point[k])) for k in range(2))


def nearest_segment(target, a, b):
    direction = sub(b, a)
    t = dot(sub(target, a), direction) / dot(direction, direction)
    return along(a, direction, min(Q(1), max(Q(0), t)))


def intersection(a, b, c, d):
    u, v = sub(b, a), sub(d, c)
    denominator = cross(u, v)
    if denominator == 0:
        return None
    delta = sub(c, a)
    t, s = cross(delta, v) / denominator, cross(delta, u) / denominator
    return along(a, u, t) if 0 <= t <= 1 and 0 <= s <= 1 else None


def clip(planes, rect):
    polygon = corners(rect)
    for x, y, bound in planes:
        result = []
        for a, b in edges(polygon):
            va = x * a[0] + y * a[1] - bound
            vb = x * b[0] + y * b[1] - bound
            if va <= 0:
                result.append(a)
            if va * vb < 0:
                result.append(along(a, sub(b, a), va / (va - vb)))
        polygon = list(dict.fromkeys(result))
        if len(polygon) < 3:
            return []
    return polygon


def possible(planes, rect):
    return all(x * (rect[0] if x >= 0 else rect[2]) +
               y * (rect[1] if y >= 0 else rect[3]) < bound for x, y, bound in planes)


def feasible_on_ray(rect, origin, direction, obstacles):
    limit = min((rect[k + 2] - origin[k]) / step if step > 0 else
                (rect[k] - origin[k]) / step for k, step in enumerate(direction) if step)
    intervals = []
    for planes in obstacles:
        low, high = Q(-1), limit + 1
        for a, b, c in planes:
            slack = c - a * origin[0] - b * origin[1]
            slope = a * direction[0] + b * direction[1]
            if slope > 0:
                high = min(high, slack / slope)
            elif slope < 0:
                low = max(low, slack / slope)
            elif slack <= 0:
                break
            if low >= high:
                break
        else:
            intervals.append((low, high))
    t = Q(0)
    for low, high in sorted(intervals):
        if low >= t:
            break
        t = max(t, high)
    return along(origin, direction, t) if t <= limit else None


def restrict_incumbent(rect, target, planes):
    ring = corners(rect)
    samples = [clamp(rect, target), *ring,
               *(nearest_segment(target, a, b) for a, b in edges(ring))]
    samples.extend(feasible_on_ray(rect, samples[0], direction, planes) for direction in RAY_DIRECTIONS)
    acceptable = [p for p in samples if p is not None and not any(forbidden(row, p) for row in planes)]
    if not acceptable:
        return rect, None
    incumbent = min(acceptable, key=lambda p: (objective(p, target), p))
    value = objective(incumbent, target)
    radius = math.isqrt(value.numerator // value.denominator)
    radius += int(radius * radius < value)
    if radius == 0:
        return rect, incumbent
    return (max(rect[0], target[0] - radius), max(rect[1], target[1] - radius),
            min(rect[2], target[0] + radius), min(rect[3], target[1] + radius)), incumbent


def _source_ref(row):
    return {key: row[key] for key in ("name", "object_id", "source_rows", "source_identity",
             "box_proof", "box_verified", "native_polygon_ids", "triangle_polygon_ids",
             "geometry_identity", "source", "raw_source", "global_source_triangle_offset",
             "object_index") if key in row}


def _verified_box(row):
    proof = row.get("box_proof")
    return row.get("box_verified") is True or proof is True or (
        isinstance(proof, dict) and (proof.get("verified") is True or proof.get("status") in {"pass", "PASS", "verified"}))


@dataclass(frozen=True)
class Obstacle:
    order: int
    name: str
    planes: tuple
    shadow: tuple
    source: dict


@dataclass(frozen=True)
class Prepared:
    rect: tuple
    restricted_rect: tuple
    target: tuple
    start: tuple
    gap: Q
    obstacles: tuple
    excluded: tuple
    incumbent: tuple | None
    receipt: dict


def prepare(problem):
    """Repeat common envelope exclusion from all source-bound exact AABBs.

    Required input: mover and obstacles with lower/upper Fraction[3], native list
    order, and positive box_verified/box_proof for mover and retained obstacles;
    domain=((xmin,xmax),(ymin,ymax)), preferred/start[2], gap. The binder owns
    raw-vertex/topology verification. Its proposed eligible list is ignored.
    """
    wall, cpu = time.perf_counter(), time.process_time()
    domain = tuple(tuple(rational(x) for x in axis) for axis in problem["domain"])
    if len(domain) != 2 or any(len(axis) != 2 or axis[0] >= axis[1] for axis in domain):
        raise ValueError("nonempty rectangular 2D domain required")
    rect = (domain[0][0], domain[1][0], domain[0][1], domain[1][1])
    target = tuple(rational(x) for x in problem["preferred"])
    start = tuple(rational(x) for x in problem.get("start", (0, 0)))
    gap = rational(problem["gap"])
    if len(start) != 2 or len(target) != 2 or gap <= 0 or clamp(rect, start) != start:
        raise ValueError("invalid fixed task")
    mover = problem["mover"]
    if not _verified_box(mover):
        raise ValueError("native axis box proof required for mover")
    moving_low = tuple(rational(x) for x in mover["lower"])
    moving_high = tuple(rational(x) for x in mover["upper"])
    if len(moving_low) != 3 or any(a >= b for a, b in zip(moving_low, moving_high, strict=True)):
        raise ValueError("invalid positive mover bounds")
    envelope_low = tuple(moving_low[k] + (domain[k][0] if k < 2 else 0) for k in range(3))
    envelope_high = tuple(moving_high[k] + (domain[k][1] if k < 2 else 0) for k in range(3))
    obstacles, excluded = [], []
    names = set()
    for index, row in enumerate(problem["obstacles"]):
        name = row["name"]
        if name in names or name == mover["name"]:
            raise ValueError("duplicate native object identity")
        names.add(name)
        low = tuple(rational(x) for x in row["lower"])
        high = tuple(rational(x) for x in row["upper"])
        if len(low) != 3 or any(a > b for a, b in zip(low, high, strict=True)):
            raise ValueError("invalid obstacle bounds")
        separation = tuple(max(low[k] - envelope_high[k], envelope_low[k] - high[k]) for k in range(3))
        axis = max(range(3), key=lambda k: (separation[k], -k))
        if separation[axis] >= gap:
            excluded.append({"order": index, "name": name, "axis": axis,
                             "envelope_separation": separation[axis], "surplus_over_gap": separation[axis] - gap,
                             "source": _source_ref(row)})
            continue
        if not _verified_box(row):
            raise ValueError("retained native object is not proven an axis box: " + name)
        if any(a >= b for a, b in zip(low, high, strict=True)):
            raise ValueError("nonpositive retained box: " + name)
        # All XY offsets where every world-axis gap is strictly below g.
        planes = ((Q(1), Q(0), high[0] - moving_low[0] + gap),
                  (Q(-1), Q(0), moving_high[0] - low[0] + gap),
                  (Q(0), Q(1), high[1] - moving_low[1] + gap),
                  (Q(0), Q(-1), moving_high[1] - low[1] + gap))
        if forbidden(planes, start):
            raise ValueError("initial state does not satisfy declared clearance: " + name)
        obstacles.append(Obstacle(index, name, planes, shadow_planes(planes, start), _source_ref(row)))
    restricted, incumbent = restrict_incumbent(rect, target, [row.shadow for row in obstacles])
    receipt = {"source_sha256": hashlib.sha256(encoded(problem)).hexdigest(),
               "source_bindings": {k: problem[k] for k in ("source", "source_identity", "identities", "binding") if k in problem},
               "mover": _source_ref(mover), "domain": domain, "preferred": target, "start": start, "gap": gap,
               "all_obstacles": len(problem["obstacles"]), "retained_obstacles": [row.name for row in obstacles],
               "excluded_obstacles": excluded, "envelope_bounds": (envelope_low, envelope_high),
               "prefilter_object_checks": len(problem["obstacles"]), "prefilter_axis_checks": 3 * len(problem["obstacles"]),
               "raw_vertex_checks": 0, "raw_vertex_check_scope": "separately bound and charged by native geometry binder",
               "analytic_incumbent": incumbent, "analytic_upper_objective_sq": None if incumbent is None else objective(incumbent, target),
               "analytic_ray_directions": RAY_DIRECTIONS, "restricted_rect": restricted,
               "prepare_wall_s": time.perf_counter() - wall, "prepare_CPU_s": time.process_time() - cpu}
    return Prepared(rect, restricted, target, start, gap, tuple(obstacles), tuple(excluded), incumbent, receipt)


class Arrangement:
    """Same incremental exact boundary candidate heap for A, L and E."""
    def __init__(self, rect, target, stats):
        self.target, self.stats = target, stats
        self.groups, self.active, self.seen, self.heap = [], [], set(), []
        self.insert(clamp(rect, target))
        self.add((), corners(rect))

    def insert(self, point):
        if point not in self.seen:
            self.seen.add(point)
            heapq.heappush(self.heap, (objective(point, self.target), point))
            self.stats["arrangement_candidates_inserted"] += 1

    def add(self, planes, polygon):
        group = edges(polygon)
        if not group:
            return
        columns = tuple(zip(*polygon, strict=True))
        bounds = tuple((min(column), max(column)) for column in columns)
        for a, b in group:
            self.insert(a)
            self.insert(nearest_segment(self.target, a, b))
        for old, previous in self.groups:
            if any(hi < other_lo or other_hi < lo for (lo, hi), (other_lo, other_hi) in zip(bounds, previous, strict=True)):
                self.stats["disjoint_polygon_pairs"] += 1
                continue
            for (a, b), (c, d) in product(group, old):
                self.stats["edge_pair_checks"] += 1
                point = intersection(a, b, c, d)
                if point is not None:
                    self.insert(point)
        self.groups.append((group, bounds))
        if planes:
            self.active.append(planes)

    def closest(self):
        while self.heap:
            point = self.heap[0][1]
            self.stats["tested_arrangement_points"] += 1
            if not any(forbidden(planes, point) for planes in self.active):
                return point
            heapq.heappop(self.heap)
        return None


def _witness(row, point, start):
    return {"obstacle_order": row.order, "obstacle": row.name, "source": row.source,
            "candidate": point, "path_interval": path_interval(row.planes, start, point)}


def validate(prepared, point, *, terminal_only=False, first_only=False):
    """Ordered original-slab validation; excluded objects rely on envelope proofs."""
    witnesses = []
    checked = 0
    for row in prepared.obstacles:
        checked += 1
        blocked = forbidden(row.planes, point) if terminal_only else path_interval(row.planes, prepared.start, point) is not None
        if blocked:
            witnesses.append(_witness(row, point, prepared.start))
            if first_only:
                break
    return witnesses, checked


def solve(prepared, mode="A"):
    if mode not in ("A", "L", "E"):
        raise ValueError("mode must be A/L/E")
    wall, cpu = time.perf_counter(), time.process_time()
    stats = {key: 0 for key in ("polygons_compiled", "shadow_constraints_added", "passes",
             "obstacle_point_checks", "edge_pair_checks", "tested_arrangement_points",
             "disjoint_polygon_pairs", "arrangement_candidates_inserted", "validation_rounds")}
    planes_for = lambda row: row.planes if mode == "E" else row.shadow
    eligible = tuple(row for row in prepared.obstacles if possible(planes_for(row), prepared.restricted_rect))
    stats["obstacles_in_objective_box"] = len(eligible)
    active = set()
    arrangement = Arrangement(prepared.restricted_rect, prepared.target, stats)
    compilation_wall = compilation_cpu = validation_wall = validation_cpu = 0.0
    trace = []

    def compile_obstacle(row):
        nonlocal compilation_wall, compilation_cpu
        before, process = time.perf_counter(), time.process_time()
        planes = planes_for(row)
        polygon = clip(planes, prepared.restricted_rect)
        arrangement.add(planes, polygon)
        active.add(row.order)
        stats["polygons_compiled"] += 1
        stats["shadow_constraints_added"] += len(planes)
        compilation_wall += time.perf_counter() - before
        compilation_cpu += time.process_time() - process

    # A and E compile complete qualified domains before solving; L starts relaxed.
    if mode != "L":
        for row in eligible:
            compile_obstacle(row)
    point = None
    while True:
        stats["passes"] += 1
        point = arrangement.closest()
        if point is None:
            break
        before, process = time.perf_counter(), time.process_time()
        violations, count = validate(prepared, point, terminal_only=mode == "E", first_only=mode == "L")
        validation_wall += time.perf_counter() - before
        validation_cpu += time.process_time() - process
        stats["obstacle_point_checks"] += count
        stats["validation_rounds"] += 1
        if not violations:
            break
        if mode != "L":
            raise AssertionError("compiled full domain disagrees with original-slab validation")
        witness = violations[0]
        if witness["obstacle_order"] in active:
            raise AssertionError("already compiled obstacle still blocks relaxed solution")
        trace.append({"round": stats["passes"], "objective_sq": objective(point, prepared.target), **witness})
        row = next(row for row in eligible if row.order == witness["obstacle_order"])
        compile_obstacle(row)
    final_path_witnesses, final_checks = (validate(prepared, point) if point is not None else ([], 0))
    result = {"status": "optimal" if point is not None else "infeasible", "mode": mode,
              "point": point, "continuous_point": point,
              "objective_sq": None if point is None else objective(point, prepared.target),
              "straight_reachable": point is not None and not final_path_witnesses,
              "quality_scope": "terminal_only_negative_control" if mode == "E" else "exact_straight_reachable_continuous_translation",
              "terminal_accepted_but_path_blocked": mode == "E" and point is not None and bool(final_path_witnesses),
              "witness_chain": trace, "final_path_obstructions": final_path_witnesses,
              "final_path_diagnostic_checks": final_checks, "excluded_certificates_reused": len(prepared.excluded),
              "compiled_obstacle_orders": sorted(active), "stats": stats,
              "phases": {"compile_wall_s": compilation_wall, "compile_CPU_s": compilation_cpu,
                         "candidate_validation_wall_s": validation_wall, "candidate_validation_CPU_s": validation_cpu},
              "prepare": prepared.receipt, "solver_wall_s": time.perf_counter() - wall,
              "solver_CPU_s": time.process_time() - cpu}
    return result


def memory():
    """Observe process lifetime peak; never attribute a carried peak to one arm."""
    if os.name != "nt":
        return {"scope": "process_lifetime_peak", "available": False}
    import ctypes
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(key, ctypes.c_size_t) for key in (
            "peak", "resident", "qp", "q", "nqp", "nq", "page", "peak_page")]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    ps = ctypes.WinDLL("psapi", use_last_error=True)
    ps.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    row = Counters()
    row.cb = ctypes.sizeof(row)
    if not ps.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(row), row.cb):
        return {"scope": "process_lifetime_peak", "available": False, "error": ctypes.get_last_error()}
    return {"scope": "process_lifetime_peak", "available": True,
            "peak_working_set_bytes": row.peak, "current_working_set_bytes": row.resident}


def benchmark(problem, output_dir=None):
    """Six predeclared permutations, preparing identical source anew for each arm.

    This function is not called by import or self_test. Root must authorize the
    frozen actual input before invoking it. Binding/capture/write/readback costs
    remain separate and must be added to any complete lifecycle comparison.
    """
    folder = None if output_dir is None else Path(output_dir).resolve()
    if folder is not None:
        if not folder.is_relative_to(PRIVATE.resolve()):
            raise ValueError("solver benchmark writes only private/solver")
        folder.mkdir(parents=True, exist_ok=False)
    plan = {"source": artifact(__file__), "input_sha256": hashlib.sha256(encoded(problem)).hexdigest(),
            "orders": ORDERS, "timing_scope": "exact source bounds preparation through candidate result and diagnostics",
            "exclusions": "Blender/capture/native binding/float projection/write/save/reopen/independent oracle excluded",
            "memory_scope": "shared process lifetime peak only; not per-route isolated peak"}
    if folder is not None:
        (folder / "PLAN.json").write_bytes(encoded(plan) + b"\n")
    rows = []
    for repeat, order in enumerate(ORDERS, 1):
        for position, mode in enumerate(order):
            before = memory()
            wall, cpu = time.perf_counter(), time.process_time()
            result = solve(prepare(problem), mode)
            elapsed, process = time.perf_counter() - wall, time.process_time() - cpu
            row = {"repeat": repeat, "order": order, "position": position,
                   "mode": mode, "total_wall_s": elapsed, "total_CPU_s": process,
                   "memory_before": before, "memory_after": memory(), "result": result}
            rows.append(row)
            if folder is not None:
                (folder / (f"{repeat:02d}_{position}_{mode}.json")).write_bytes(encoded(row) + b"\n")
    baseline = next(row["result"] for row in rows if row["mode"] == "A")
    quality_equal = all(row["result"]["point"] == baseline["point"] and
                        row["result"]["objective_sq"] == baseline["objective_sq"] and
                        row["result"]["straight_reachable"] for row in rows if row["mode"] in "AL")
    routes = {mode: {"wall_s": [row["total_wall_s"] for row in rows if row["mode"] == mode],
                     "CPU_s": [row["total_CPU_s"] for row in rows if row["mode"] == mode],
                     "median_wall_s": statistics.median(row["total_wall_s"] for row in rows if row["mode"] == mode)} for mode in "ALE"}
    pair_wins = sum(next(row["total_wall_s"] for row in rows if row["repeat"] == repeat and row["mode"] == "L") <
                    next(row["total_wall_s"] for row in rows if row["repeat"] == repeat and row["mode"] == "A") for repeat in range(1, 7))
    report = {"status": "PASS" if quality_equal else "FAIL", "plan": plan, "rows": rows,
              "A_L_exact_equal": quality_equal, "routes": routes, "L_faster_pairs_of_six": pair_wins,
              "E_timing_not_equal_quality": True, "complete_lifecycle_speedup_claim": False}
    if folder is not None:
        (folder / "RESULT.json").write_bytes(encoded(report) + b"\n")
    return report


def self_test():
    def box(name, lower, upper):
        return {"name": name, "lower": tuple(map(Q, lower)), "upper": tuple(map(Q, upper)),
                "box_verified": True, "source_rows": {"synthetic": True}}
    mover = box("mover", (-Q(1, 4),) * 3, (Q(1, 4),) * 3)
    wall = box("wall", (-Q(1, 4), -9, -3), (Q(1, 4), 9, 3))
    problem = {"mover": mover, "obstacles": [wall, box("far", (20, 20, 20), (21, 21, 21))],
               "domain": ((-4, 4), (-4, 4)), "preferred": (2, 0), "start": (-2, 0), "gap": Q(1, 64)}
    prepared = prepare(problem)
    results = {mode: solve(prepared, mode) for mode in "ALE"}
    assert results["A"]["point"] == results["L"]["point"] == (-Q(33, 64), Q(0))
    assert results["A"]["straight_reachable"] and results["L"]["straight_reachable"]
    assert results["E"]["point"] == (Q(2), Q(0)) and results["E"]["terminal_accepted_but_path_blocked"]
    assert len(prepared.excluded) == 1 and results["L"]["witness_chain"][0]["obstacle"] == "wall"
    checks = 5
    # Shadow equivalence over a rational grid, including safe touching origins.
    for start in ((Q(-2), Q(0)), (-Q(33, 64), Q(0))):
        shadow = shadow_planes(prepared.obstacles[0].planes, start)
        for x, y in product(range(-12, 13), repeat=2):
            point = (Q(x, 3), Q(y, 3))
            assert forbidden(shadow, point) == (path_interval(prepared.obstacles[0].planes, start, point) is not None)
            checks += 1
    # Domain boundary remains allowed at exactly the declared clearance.
    touch = (-Q(33, 64), Q(0))
    assert path_interval(prepared.obstacles[0].planes, problem["start"], touch) is None
    assert not forbidden(prepared.obstacles[0].planes, touch)
    checks += 2
    assert sorted(ORDERS) == sorted("".join(p) for p in __import__("itertools").permutations("ALE"))
    checks += 1
    print(json.dumps({"status": "PASS", "checks": checks, "actual_assets_read": False,
                      "actual_benchmark_run": False}))
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("synthetic",))
    args = parser.parse_args()
    self_test()
