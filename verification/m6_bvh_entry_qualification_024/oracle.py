"""024 independent rational exhaustive oracle and isolated A/O/T adversaries.

The reference distance below imports no product geometric predicate or BVH. It
enumerates closed convex-hull feature distances with Fraction arithmetic. Actual
MCP admission, scene selection and client cancellation remain entry-run evidence.
"""
from __future__ import annotations

import argparse
import copy
from decimal import Decimal, localcontext
from fractions import Fraction as Q
import hashlib
import importlib
import json
import math
from pathlib import Path
import random
import struct
import sys
import time
from types import ModuleType, SimpleNamespace


HERE = Path(__file__).resolve().parent
A_BLOB = "e357a3b524cde950ee73d10df5f52e82903bfff1"


def add(a, b): return tuple(x + y for x, y in zip(a, b))
def sub(a, b): return tuple(x - y for x, y in zip(a, b))
def scale(a, t): return tuple(x * t for x in a)
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def squared(a, b): return dot(sub(a, b), sub(a, b))
def rational_point(p): return tuple(Q(float(x)) for x in p)


def hull(points):
    points = tuple(dict.fromkeys(points))
    if len(points) == 3 and any(cross(sub(points[1], points[0]), sub(points[2], points[0]))):
        return points
    return (min(points), max(points)) if min(points) != max(points) else (min(points),)


def edges(points):
    return list(zip(points, points[1:] + points[:1])) if len(points) == 3 else [points] if len(points) == 2 else []


def point_segment(p, a, b):
    direction = sub(b, a)
    length = dot(direction, direction)
    t = max(Q(0), min(Q(1), dot(sub(p, a), direction) / length)) if length else Q(0)
    q = add(a, scale(direction, t))
    return squared(p, q), q


def inside_plane_triangle(p, tri):
    a, b, c = tri
    u, v, w = sub(b, a), sub(c, a), sub(p, a)
    uu, uv, vv = dot(u, u), dot(u, v), dot(v, v)
    determinant = uu*vv - uv*uv
    s = (vv*dot(w, u) - uv*dot(w, v)) / determinant
    t = (uu*dot(w, v) - uv*dot(w, u)) / determinant
    return s >= 0 and t >= 0 and s+t <= 1


def point_hull(p, tri):
    candidates = [(squared(p, q), q) for q in tri]
    candidates += [point_segment(p, a, b) for a, b in edges(tri)]
    if len(tri) == 3:
        normal = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]))
        q = sub(p, scale(normal, dot(sub(p, tri[0]), normal) / dot(normal, normal)))
        if inside_plane_triangle(q, tri):
            candidates.append((squared(p, q), q))
    return min(candidates)


def segment_segment(a, b, c, d):
    candidates = []
    for p in (a, b):
        distance, q = point_segment(p, c, d)
        candidates.append((distance, p, q))
    for q in (c, d):
        distance, p = point_segment(q, a, b)
        candidates.append((distance, p, q))
    u, v, w = sub(b, a), sub(d, c), sub(a, c)
    uu, uv, vv = dot(u, u), dot(u, v), dot(v, v)
    determinant = uu*vv - uv*uv
    if determinant:
        s = (uv*dot(v, w) - vv*dot(u, w)) / determinant
        t = (uu*dot(v, w) - uv*dot(u, w)) / determinant
        if 0 <= s <= 1 and 0 <= t <= 1:
            p, q = add(a, scale(u, s)), add(c, scale(v, t))
            candidates.append((squared(p, q), p, q))
    return min(candidates)


def segment_face_contact(a, b, tri):
    normal = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]))
    start, delta = dot(normal, sub(a, tri[0])), dot(normal, sub(b, a))
    if delta:
        t = -start / delta
        if 0 <= t <= 1:
            point = add(a, scale(sub(b, a), t))
            if inside_plane_triangle(point, tri):
                return point
    return None


def triangle_distance(first, second):
    """Independent exact closed-hull minimum, including point/line degenerates."""
    a, b = hull(first), hull(second)
    result = []
    for p in a:
        distance, q = point_hull(p, b)
        result.append((distance, p, q))
    for q in b:
        distance, p = point_hull(q, a)
        result.append((distance, p, q))
    for x, y in edges(a):
        if len(b) == 3:
            p = segment_face_contact(x, y, b)
            if p is not None:
                result.append((Q(0), p, p))
        for z, w in edges(b):
            result.append(segment_segment(x, y, z, w))
    if len(a) == 3:
        for x, y in edges(b):
            p = segment_face_contact(x, y, a)
            if p is not None:
                result.append((Q(0), p, p))
    return min(result)


def mesh(triangles):
    coordinates = [tuple(map(float, p)) for tri in triangles for p in tri]
    return SimpleNamespace(vertices=coordinates, faces=[(3*i, 3*i+1, 3*i+2) for i in range(len(triangles))])


def point_tri(p): return (p, p, p)


def exhaustive(left, right):
    first = [tuple(rational_point(left.vertices[i]) for i in f) for f in left.faces]
    second = [tuple(rational_point(right.vertices[i]) for i in f) for f in right.faces]
    best, pair, witness = None, None, None
    count = 0
    for i, a in enumerate(first):
        for j, b in enumerate(second):
            count += 1
            distance, p, q = triangle_distance(a, b)
            if best is None or (distance, i, j) < (best, *pair):
                best, pair, witness = distance, (i, j), (p, q)
    return {"distance_squared": best, "input_pair": pair, "one_independent_witness": witness,
            "full_pair_count": count, "hulls": (first, second)}


def nearest_float_sqrt(value):
    """Certify the binary64 rounding cell using exact squared midpoint bounds."""
    if value == 0:
        return 0.0
    with localcontext() as context:
        context.prec = 200
        approximate = float((Decimal(value.numerator) / Decimal(value.denominator)).sqrt())
    candidates = {approximate, math.nextafter(approximate, 0.0), math.nextafter(approximate, math.inf)}
    for current in sorted(candidates):
        if not math.isfinite(current) or current < 0:
            continue
        lower, upper = math.nextafter(current, 0.0), math.nextafter(current, math.inf)
        if not math.isfinite(upper):
            continue
        lo, hi = (Q(lower)+Q(current))/2, (Q(current)+Q(upper))/2
        even = struct.unpack("<Q", struct.pack("<d", current))[0] % 2 == 0
        if (value > lo*lo or even and value == lo*lo) and (value < hi*hi or even and value == hi*hi):
            return current
    raise AssertionError("independent square-root rounding cell not established")


def key_fraction(key):
    n, d, exponent = key
    return Q(n, d) * (Q(2)**exponent)


PUBLIC_FIELDS = ("measurement_valid", "distance_m", "point_a_world", "point_b_world", "direction_a_to_b",
                 "witness_status", "direction_status", "topology", "method", "reason", "direction_reason",
                 "witness_reason", "witness_triangle_indices", "exact_witness_triangles", "_exact_distance_sq")


def run_engine(engine, left, right, *, checkpoint=None, prepared=None, trees=None, boundary=None):
    trace, holder, diagnostics = [], {}, {}
    def check(stage):
        trace.append(stage)
        if checkpoint is not None:
            checkpoint(stage)
    result = engine.measure_surface_proximity(left, right, check, diagnostics=diagnostics,
        retain_exact_rank=True, retain_witness_triangles=True, _prepared_holder=holder,
        _prepared_pair=prepared, _prepared_trees=trees, _boundary_contact=boundary)
    return result, holder, diagnostics, trace


def validate_measurement(result, holder, reference):
    assert result["measurement_valid"] is True, result
    assert key_fraction(result["_exact_distance_sq"]) == reference["distance_squared"]
    assert result["distance_m"] == nearest_float_sqrt(reference["distance_squared"])
    pair = holder["pair"]
    origin, factor = pair[2], pair[3]
    points = tuple(tuple(origin[k] + Q(p[k], factor) for k in range(3)) for p in holder["witness_points"])
    winning = result.get("witness_triangle_indices") or result.get("exact_witness_triangles", {}).get("indices")
    if winning is not None:
        assert tuple(winning) == reference["input_pair"], (winning, reference["input_pair"])
    assert squared(*points) == reference["distance_squared"]
    for side, index in enumerate(reference["input_pair"]):
        assert point_hull(points[side], hull(reference["hulls"][side][index]))[0] == 0
    if result["witness_status"] == "measured":
        world = (result["point_a_world"], result["point_b_world"])
        assert abs(math.dist(*world) - result["distance_m"]) <= 1e-9
        rounded_membership = all(point_hull(rational_point(p), hull(reference["hulls"][s][reference["input_pair"][s]]))[0] == 0
                                 for s, p in enumerate(world))
        if not rounded_membership:
            exact = result.get("exact_witness_triangles")
            assert exact and tuple(exact["indices"]) == reference["input_pair"]
            assert tuple(tuple(Q(x) for x in p) for p in exact["points_m"]) == points
    return {"canonical_input_pair": list(reference["input_pair"]),
            "native_fixture_source_face_pair": [1001+3*reference["input_pair"][0], 9007+5*reference["input_pair"][1]],
            "rational_distance_squared": str(reference["distance_squared"]),
            "exact_selected_witness_world": [[str(x) for x in p] for p in points],
            "public_result": {k: result[k] for k in PUBLIC_FIELDS if k in result}}


def fixtures():
    a = ((0, 0, 0), (2, 0, 0), (0, 2, 0))
    cases = [
        ("positive_parallel", mesh([a]), mesh([tuple((x, y, z+2) for x, y, z in a)])),
        ("zero_transverse", mesh([a]), mesh([((.5, .5, -1), (.5, .5, 1), (1, 1, 1))])),
        ("zero_closed_boundary", mesh([a]), mesh([((2, 0, 0), (3, 0, 1), (3, 1, 1))])),
        ("degenerate_segment_face", mesh([((.5, .5, -1), (.5, .5, 1), (.5, .5, 1))]), mesh([a])),
        ("rational_public_witness", mesh([point_tri((0, 0, 0))]), mesh([((1, 0, 1), (0, 2, 1), (0, 2, 1))])),
    ]
    origin = 2**40
    shifted_left = mesh([point_tri((origin, origin, origin))])
    cases.append(("far_origin_exact_points", shifted_left, mesh([point_tri((origin+1, origin+2, origin+3))])))
    cases.append(("far_origin_unpublishable_fractional_witness", shifted_left,
                  mesh([((origin+1, origin, origin+1), (origin, origin+2, origin+1), (origin, origin+2, origin+1))])))
    for count in (256, 257):
        cases.append((f"linear_boundary_{count}", mesh([point_tri((0, 0, 0))]),
                      mesh([point_tri((2+i, 0, 0)) for i in range(count)])))
    repeated = mesh([point_tri((0, 0, 0)) for _ in range(17)])
    # Low-X leaves make row1 appear before the same-distance canonical row0.
    cases.append(("earlier_equal_pair_discovered_late", repeated,
                  mesh([point_tri((1, 0, 0)), *[point_tri((-1, 0, 0)) for _ in range(16)]])))
    segment = ((1, 0, 1), (0, 1, 1), (0, 1, 1))
    # A first incumbent 3/2 must not prune a later node with integer bound 1.
    cases.append(("integer_floor_is_not_exact_equality", repeated,
                  mesh([segment, point_tri((0, 0, 1)), *([segment]*7), *([point_tri((0, 0, 1))]*8)])))
    rng = random.Random(240926)
    for number in range(12):
        first = [tuple(tuple(rng.randint(-4, 4) for _ in range(3)) for _ in range(3)) for _ in range(3)]
        second = [tuple(tuple(rng.randint(-4, 4) for _ in range(3)) for _ in range(3)) for _ in range(4)]
        cases.append((f"seeded_exact_exhaustive_{number:02}", mesh(first), mesh(second)))
    return cases


class RequestStopped(RuntimeError):
    pass


def _stop_control(engine, left, right, target, kind):
    stages = []
    def checkpoint(stage):
        stages.append(stage)
        if stage == target:
            raise RequestStopped(kind)
    try:
        run_engine(engine, left, right, checkpoint=checkpoint)
    except RequestStopped as error:
        assert str(error) == kind and target in stages
        return {"status": "pass", "target_stage": target, "stop_kind": kind,
                "result_returned_or_published": False, "checkpoint_count": len(stages),
                "scope": "offline injected checkpoint; actual MCP lifecycle measured separately"}
    raise AssertionError("cancelled/expired checkpoint returned a publishable result: " + target)


def helper_controls(engine):
    work = engine._Work(lambda _: None, {})
    def node(x): return ((x, 0, 0), (x, 0, 0), 1, [0], None, None)
    key8 = engine._queue_distance(node(0), node(8), 3, work)
    key15 = engine._queue_distance(node(0), node(15), 3, work)
    assert key8 == key15 == 1 and 8*8 != 15*15
    assert engine._aabb_exceeds_best(((0, 0), (0, 0), (0, 0)), ((1, 1), (0, 0), (0, 0)), (3, 2)) is False
    equal_guard = "not_applicable_original_or_order_only"
    if hasattr(engine, "_aabb_equals_best"):
        zero = ((0, 0), (0, 0), (0, 0))
        assert not engine._aabb_equals_best(zero, ((1, 1), (0, 0), (0, 0)), (3, 2))
        assert not engine._aabb_equals_best(zero, ((8, 8), (0, 0), (0, 0)), (225, 1))
        assert engine._aabb_equals_best(zero, ((15, 15), (0, 0), (0, 0)), (225, 1))
        assert engine._aabb_equals_best(zero, ((0, 0), (0, 0), (0, 0)), (0, 1))
        equal_guard = "pass_exact_unshifted_cross_equality_including_zero"
    rounded = []
    for n, d, factor in ((2, 1, 1), (9, 5, 1), ((2**53+1)**2, 2**106, 1), (3, 1, 1 << 1075)):
        value = Q(n, d*factor*factor)
        answer = engine._rounded_distance(n, d, factor)
        assert answer == nearest_float_sqrt(value)
        rounded.append({"squared": str(value), "float_hex": answer.hex()})
    refusals = []
    for n, d, factor, expected in ((1, 1, 1 << 1075, "surface_distance_below_float_resolution"),
                                    (1 << 2048, 1, 1, "surface_distance_outside_float_range")):
        try:
            engine._rounded_distance(n, d, factor)
        except engine._DomainError as error:
            assert str(error) == expected
            refusals.append(expected)
        else:
            raise AssertionError("publication limit was silently rounded")
    assert engine._bounded((1 << engine.MAX_BITS)-1) == (1 << engine.MAX_BITS)-1
    try:
        engine._bounded(1 << engine.MAX_BITS)
    except engine._DomainError as error:
        assert str(error) == "surface_exact_bit_budget"
    else:
        raise AssertionError("exact bit limit widened")
    return {"shifted_heap_key_collision": {"shift": 3, "key": key8, "true_bounds": [64, 225]},
            "integer_bound_equal_floor_not_real_upper": {"lower": 1, "upper": "3/2", "strict_prune": False},
            "rounded_distance_cells": rounded, "publication_refusals": refusals,
            "T_exact_equality_guard": equal_guard,
            "MAX_BITS_exact_boundary": engine.MAX_BITS}


def self_test():
    expected = {"positive_parallel": Q(4), "zero_transverse": Q(0), "zero_closed_boundary": Q(0),
                "degenerate_segment_face": Q(0), "rational_public_witness": Q(9, 5),
                "far_origin_exact_points": Q(14), "far_origin_unpublishable_fractional_witness": Q(9, 5),
                "linear_boundary_256": Q(4), "linear_boundary_257": Q(4),
                "earlier_equal_pair_discovered_late": Q(1), "integer_floor_is_not_exact_equality": Q(1)}
    checked = 0
    for name, left, right in fixtures():
        result = exhaustive(left, right)
        if name in expected:
            assert result["distance_squared"] == expected[name], (name, result["distance_squared"])
            checked += 1
        if name == "earlier_equal_pair_discovered_late":
            assert result["input_pair"] == (0, 0)
        if name == "integer_floor_is_not_exact_equality":
            assert result["input_pair"] == (0, 1)
        if name.startswith("seeded_exact"):
            # Independent symmetry/translation/axis/scale controls on exact data.
            a = tuple(rational_point(left.vertices[i]) for i in left.faces[0])
            b = tuple(rational_point(right.vertices[i]) for i in right.faces[0])
            value = triangle_distance(a, b)[0]
            assert triangle_distance(b, a)[0] == value
            transform = lambda p: (2*p[2]+11, 2*p[0]-3, 2*p[1]+7)
            assert triangle_distance(tuple(map(transform, a)), tuple(map(transform, b)))[0] == 4*value
    assert nearest_float_sqrt(Q(9, 5)) == math.sqrt(1.8)
    return {"status": "pass", "independent_analytic_golden_cases": checked,
            "seeded_symmetry_and_affine_controls": 12, "actual_runtime_required_for_A_O_T": True}


def run_suite(engines):
    start, cpu = time.perf_counter(), time.process_time()
    if set(engines) != {"A", "O", "T"}:
        raise ValueError("all three independent isolated A/O/T modules required")
    sources = {}
    for name, engine in engines.items():
        raw = Path(engine.__file__).read_bytes()
        sources[name] = {"path": str(Path(engine.__file__).resolve()), "sha256": hashlib.sha256(raw).hexdigest(),
                         "git_blob_sha1": hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()}
    assert sources["A"]["git_blob_sha1"] == A_BLOB, "A is not the fixed runtime source"
    cases = fixtures()
    results, raw_runtime = {}, {}
    for name, left, right in cases:
        reference = exhaustive(left, right)
        arms, exact_witnesses = {}, []
        for route, engine in engines.items():
            result, holder, diagnostics, trace = run_engine(engine, left, right)
            proof = validate_measurement(result, holder, reference)
            arms[route] = {**proof, "diagnostics": diagnostics, "checkpoint_count": len(trace)}
            exact_witnesses.append(proof["exact_selected_witness_world"])
            if name.startswith("linear_boundary_"):
                expected_trees = 0 if reference["full_pair_count"] <= 256 else 2
                assert diagnostics["tree_builds"] == expected_trees
            raw_runtime[(name, route)] = (result, holder, trace)
        assert arms["A"]["public_result"] == arms["O"]["public_result"] == arms["T"]["public_result"]
        assert exact_witnesses[0] == exact_witnesses[1] == exact_witnesses[2]
        if name == "rational_public_witness":
            assert reference["distance_squared"] == Q(9, 5)
            assert all("exact_witness_triangles" in arm["public_result"] for arm in arms.values())
        if name == "far_origin_unpublishable_fractional_witness":
            assert all(arm["public_result"]["witness_status"] == "unknown" for arm in arms.values())
        results[name] = {"full_pair_count": reference["full_pair_count"], "independent_exhaustive_squared": str(reference["distance_squared"]),
                         "canonical_input_pair": list(reference["input_pair"]), "arms": arms}
    controls, helpers, tree_reuse = {}, {}, {}
    left, right = next((l, r) for n, l, r in cases if n == "earlier_equal_pair_discovered_late")
    for route, engine in engines.items():
        trace = raw_runtime[("earlier_equal_pair_discovered_late", route)][2]
        targets = ["surface_proximity_admission", "surface_proximity_surface_bvh_build",
                   "surface_proximity_node_pair_visits", "surface_proximity_publish", "surface_proximity_complete"]
        if route != "A":
            targets += ["surface_proximity_source_min_index", "surface_proximity_source_min_leaf_indices"]
        controls[route] = []
        for target in targets:
            assert target in trace, (route, target)
            for kind in ("cancelled", "expired_original_deadline"):
                controls[route].append(_stop_control(engine, left, right, target, kind))
        # A single unchanged original absolute logical deadline is checked across
        # admission and downstream work, and is never reset by index/traversal.
        clock = {"ticks": 0}
        deadline = 2
        def original_deadline(stage):
            clock["ticks"] += 1
            if clock["ticks"] >= deadline:
                raise RequestStopped("expired_original_absolute_test_deadline")
        try:
            run_engine(engine, left, right, checkpoint=original_deadline)
        except RequestStopped:
            assert clock["ticks"] == deadline
        else:
            raise AssertionError("original absolute logical deadline was reset")
        helpers[route] = helper_controls(engine)
        initial, holder, _, _ = run_engine(engine, left, right)
        reused, reuse_holder, diag, _ = run_engine(engine, left, right, prepared=holder["pair"], trees=holder["trees"])
        assert {k: initial[k] for k in PUBLIC_FIELDS if k in initial} == {k: reused[k] for k in PUBLIC_FIELDS if k in reused}
        assert diag["shared_trees"] and diag["tree_builds"] == 0
        changed_roots = dict(holder["trees"])
        changed_roots["roots"] = copy.deepcopy(holder["trees"]["roots"])
        again, _, replacement_diag, _ = run_engine(engine, left, right, prepared=holder["pair"], trees=changed_roots)
        assert {k: initial[k] for k in PUBLIC_FIELDS if k in initial} == {k: again[k] for k in PUBLIC_FIELDS if k in again}
        tree_reuse[route] = {"same_roots": diag, "replacement_root_identity": replacement_diag}
        ranked = engine._rank_surface_results({"z": initial, "a": reused, "unresolved": {"measurement_valid": False, "reason": "fixture_unknown"}}, lambda _: None)
        assert ranked["ordered_object_id_groups"] == [["a", "z"]] and ranked["status"] == "partial"
    for route, engine in engines.items():
        assert hashlib.sha256(Path(engine.__file__).read_bytes()).hexdigest() == sources[route]["sha256"]
    return {"status": "pass", "synthetic_and_offline_only": True, "sources": sources,
            "reference_method": "independent Fraction closed-hull feature enumeration; no product predicate or spatial pruning",
            "source_mapping_scope": "explicit fixture input row to synthetic native face IDs; actual host selection mapping is separate entry evidence",
            "fixtures": results, "checkpoint_controls": controls, "arithmetic_helpers": helpers,
            "tree_reuse_lifecycle": tree_reuse, "object_level_equal_distance_group": ["a", "z"],
            "real_Blender_or_MCP_runs": 0, "wall_s": time.perf_counter()-start, "cpu_s": time.process_time()-cpu}


def load_engines(runtime_root):
    result = {}
    for route in ("A", "O", "T"):
        package_path = Path(runtime_root) / route / "repo/human_eye_plugin"
        alias = "_bvh024_oracle_" + route
        package = ModuleType(alias)
        package.__path__ = [str(package_path.resolve())]
        sys.modules[alias] = package
        result[route] = importlib.import_module(alias + ".surface_proximity")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, default=HERE / "private/runtime")
    parser.add_argument("--output", type=Path, default=HERE / "private/ORACLE.json")
    args = parser.parse_args()
    start = time.perf_counter()
    try:
        result = run_suite(load_engines(args.runtime_root))
    except Exception as error:
        result = {"status": "fail", "reason": repr(error), "wall_s": time.perf_counter()-start,
                  "synthetic_and_offline_only": True}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
        raise
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n").encode()
    with args.output.open("xb") as stream:
        stream.write(payload)
    print(json.dumps({"status": result["status"], "path": str(args.output.resolve()), "bytes": len(payload),
                      "sha256": hashlib.sha256(payload).hexdigest(), "wall_s": result["wall_s"], "cpu_s": result["cpu_s"]}))


if __name__ == "__main__":
    main()
