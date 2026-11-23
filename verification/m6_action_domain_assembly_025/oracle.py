"""Independent raw-geometry, rational arrangement and readback oracle for 025.

No candidate imports. Whole-scene raw world vertices/native triangle rows are
the authority. AABB exclusions are sufficient for arbitrary enclosed geometry;
every nonexcluded obstacle and the mover must independently certify as a box.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from fractions import Fraction as Q
import hashlib
import itertools
import json
import math
from pathlib import Path
import time


DOMAIN = ((Q(-101, 100), Q(0)), (Q(-13, 50), Q(0)))
PREFERRED = (Q(-1), Q(-1, 4))
POSITIVE = (Q(-4, 5), Q(-3, 20))
GAP = Q(1, 1024)


def q(value):
    if isinstance(value, Q): return value
    if isinstance(value, str): return Q(value)
    if isinstance(value, int): return Q(value)
    if hasattr(value, "as_integer_ratio"):
        return Q(*value.as_integer_ratio())
    raise ValueError("finite exact rational/encoded binary64 number required")


def json_safe(value):
    if isinstance(value, Q): return str(value)
    if isinstance(value, dict): return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)): return [json_safe(x) for x in value]
    return value


def _digest(value):
    return hashlib.sha256(json.dumps(json_safe(value), sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def sub(a, b): return tuple(x-y for x, y in zip(a, b))
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def objective(p, preferred): return sum((x-y)**2 for x, y in zip(p, preferred))


def world_objects(raw):
    """Accept raw normalized objects/meshes; never read a supplied box bound."""
    scale_length = Q(1)
    if isinstance(raw, dict):
        scale_length = q(raw.get("source", {}).get("scale_length", 1)) if isinstance(raw.get("source"), dict) else Q(1)
        raw = raw.get("capture", raw)
        raw = raw.get("objects", raw.get("meshes"))
    if not isinstance(raw, (tuple, list)) or not raw:
        raise ValueError("complete raw world objects required")
    result, names = [], set()
    for row in raw:
        name = row["name"]
        if name in names:
            raise ValueError("duplicate raw object name")
        names.add(name)
        evaluated = row.get("evaluated", row)
        source = evaluated.get("vertices_world_m", evaluated.get("vertices_world", evaluated.get("vertices")))
        vertices = tuple(tuple(q(x) for x in p) for p in source)
        faces = tuple(tuple(map(int, tri)) for tri in evaluated.get("triangles", evaluated.get("faces")))
        if not vertices or any(len(p) != 3 for p in vertices) or not faces or any(
                len(tri) != 3 or min(tri) < 0 or max(tri) >= len(vertices) for tri in faces):
            raise ValueError("malformed complete native triangle source")
        ids = tuple(evaluated.get("source_ids", row.get("source_ids", range(len(vertices)))))
        if len(ids) != len(vertices) or len(set(ids)) != len(ids):
            raise ValueError("source vertex row identity not unique")
        native_rows = tuple(evaluated.get("source_triangle_indices", row.get("source_triangle_indices", range(len(faces)))))
        if len(native_rows) != len(faces) or len(set(native_rows)) != len(native_rows):
            raise ValueError("native triangle row identity not unique")
        lower = tuple(min(p[k] for p in vertices) for k in range(3))
        upper = tuple(max(p[k] for p in vertices) for k in range(3))
        result.append({"name": name, "object_id": row.get("object_id", name), "vertices": vertices,
                       "faces": faces, "source_ids": ids, "native_rows": native_rows,
                       "lower": lower, "upper": upper, "raw": row, "scale_length": scale_length,
                       "source_sha256": _digest([name, row.get("object_id", name), vertices, faces, ids, native_rows,
                                                  evaluated.get("polygons"), evaluated.get("triangle_polygons")])})
    return result


def _bodies(raw):
    return raw if isinstance(raw, (tuple, list)) and raw and "raw" in raw[0] and "lower" in raw[0] else world_objects(raw)


def certify_box(body):
    """Exact eight-corner, six-square, closed oriented native triangulation proof."""
    vertices, faces = body["vertices"], body["faces"]
    lo, hi = body["lower"], body["upper"]
    reasons, planes, directed, orientation = [], defaultdict(list), Counter(), []
    corners = set(itertools.product(*[(a, b) for a, b in zip(lo, hi)]))
    used = {i for tri in faces for i in tri}
    if any(a >= b for a, b in zip(lo, hi)): reasons.append("zero_width_box")
    if set(vertices) != corners or used != set(range(len(vertices))): reasons.append("native_vertices_not_exact_eight_corners_or_unused_rows")
    for row, face in enumerate(faces):
        points = [vertices[i] for i in face]
        normal = cross(sub(points[1], points[0]), sub(points[2], points[0]))
        axes = [k for k in range(3) if normal[k] != 0]
        if len(set(face)) != 3 or len(axes) != 1:
            reasons.append("non_axis_or_degenerate_native_triangle")
            continue
        axis = axes[0]
        side = 0 if all(p[axis] == lo[axis] for p in points) else 1 if all(p[axis] == hi[axis] for p in points) else None
        if side is None:
            reasons.append("triangle_not_on_box_boundary")
            continue
        planes[(axis, side)].append(row)
        orientation.append((normal[axis] > 0) == bool(side))
        for a, b in zip(face, face[1:]+face[:1]): directed[(a, b)] += 1
    for axis in range(3):
        varying = [k for k in range(3) if k != axis]
        for side in (0, 1):
            rows = planes[(axis, side)]
            if len(rows) != 2:
                reasons.append("box_face_not_two_native_triangles")
                continue
            first, second = (set(faces[i]) for i in rows)
            shared = first & second
            if len(first | second) != 4 or len(shared) != 2:
                reasons.append("box_face_native_cover_not_square")
            else:
                a, b = [vertices[i] for i in shared]
                if not all(a[k] != b[k] for k in varying): reasons.append("box_face_shared_edge_not_diagonal")
    if not directed or any(count != 1 or directed[(b, a)] != 1 for (a, b), count in directed.items()):
        reasons.append("native_triangulation_not_closed_oriented")
    if orientation and not (all(orientation) or not any(orientation)): reasons.append("mixed_native_box_orientation")
    return {"qualified": not reasons, "reasons": sorted(set(reasons)), "world_lower": lo, "world_upper": hi,
            "source_sha256": body["source_sha256"], "source_vertex_ids": body["source_ids"],
            "native_face_rows_by_plane": {f"{axis}:{side}": [body["native_rows"][i] for i in rows]
                                           for (axis, side), rows in sorted(planes.items())},
            "orientation": "outward" if orientation and all(orientation) else "inward" if orientation and not any(orientation) else "unqualified"}


def swept_exclusions(bodies, mover, domain=DOMAIN, gap=GAP, *, mover_error=(Q(0),)*3, obstacle_errors=None):
    lower = tuple(mover["lower"][k] + (domain[k][0] if k < 2 else 0) - mover_error[k] for k in range(3))
    upper = tuple(mover["upper"][k] + (domain[k][1] if k < 2 else 0) + mover_error[k] for k in range(3))
    excluded, retained = [], []
    for body in bodies:
        if body["name"] == mover["name"]: continue
        error = (obstacle_errors or {}).get(body["name"], (Q(0),)*3)
        gaps = tuple(max(body["lower"][k]-error[k]-upper[k], lower[k]-body["upper"][k]-error[k], Q(0)) for k in range(3))
        best = max(gaps)
        record = {"name": body["name"], "object_id": body["object_id"], "source_sha256": body["source_sha256"],
                  "axis_gap_lower_bounds": gaps, "best_axis": gaps.index(best), "gap_lower_bound": best,
                  "excess_above_required_gap": best-gap}
        (excluded if best >= gap else retained).append(record)
    return {"excluded": excluded, "retained": retained, "swept_lower": lower, "swept_upper": upper,
            "tightest_excluded": min(excluded, key=lambda r: (r["gap_lower_bound"], r["name"])) if excluded else None}


def forbidden_time_interval(mover, obstacle, displacement, clearance=GAP):
    """Intersect open coordinate inequalities with closed t in [0,1]."""
    delta = tuple(map(q, displacement)) + ((Q(0),) if len(displacement) == 2 else ())
    lows, highs = [], []
    for axis in range(3):
        low = obstacle["lower"][axis]-mover["upper"][axis]-clearance
        high = obstacle["upper"][axis]-mover["lower"][axis]+clearance
        velocity = delta[axis]
        if not velocity:
            if not low < 0 < high: return None
        else:
            a, b = low/velocity, high/velocity
            lows.append((min(a, b), axis))
            highs.append((max(a, b), axis))
    first = max([Q(0)] + [x for x, _ in lows])
    last = min([Q(1)] + [x for x, _ in highs])
    first_open = any(x == first for x, _ in lows)
    last_open = any(x == last for x, _ in highs)
    if first > last or first == last and (first_open or last_open): return None
    return {"object": obstacle["name"], "object_id": obstacle["object_id"], "lower": first, "upper": last,
            "lower_open": first_open, "upper_open": last_open,
            "entry_axes": [k for x, k in lows if x == first], "exit_axes": [k for x, k in highs if x == last],
            "source_sha256": obstacle["source_sha256"],
            "native_faces": certify_box(obstacle)["native_face_rows_by_plane"]}


def path_intervals(mover, obstacles, displacement, clearance=GAP):
    records = [forbidden_time_interval(mover, body, displacement, clearance) for body in obstacles]
    return sorted((r for r in records if r is not None), key=lambda r: (r["lower"], r["upper"], r["object"]))


def path_margin(mover, obstacles, displacement, *, mover_error=(Q(0),)*3, obstacle_errors=None):
    """Exact 3D lower clearance for every t, including worst coordinate errors.

    min_t max(axis gap) is the stipulated axis criterion. The Euclidean AABB
    distance is also minimized independently as a piecewise quadratic. Enlarged
    boxes include actual per-vertex linear readback interpolation when residuals
    are bounded by mover_error. This proves no Blender animation trajectory.
    """
    delta = tuple(map(q, displacement)) + ((Q(0),) if len(displacement) == 2 else ())
    error = tuple(map(q, mover_error))
    results = []
    for body in obstacles:
        other = tuple(map(q, (obstacle_errors or {}).get(body["name"], (Q(0),)*3)))
        axis_lines, lines = [], [(Q(0), Q(0))]
        for k in range(3):
            values = [(-delta[k], body["lower"][k]-other[k]-mover["upper"][k]-error[k]),
                      (delta[k], mover["lower"][k]-error[k]-body["upper"][k]-other[k]), (Q(0), Q(0))]
            axis_lines.append(values)
            lines.extend(values[:2])
        probes = {Q(0), Q(1)}
        for (a, b), (c, d) in itertools.combinations(lines, 2):
            if a != c and 0 <= (d-b)/(a-c) <= 1: probes.add((d-b)/(a-c))
        axis_value, axis_t = min((max(a*t+b for a, b in lines), t) for t in probes)
        ordered = sorted(probes)
        euclidean = []
        for first, last in zip(ordered, ordered[1:]):
            middle = (first+last)/2
            active = [max(values, key=lambda line: line[0]*middle+line[1]) for values in axis_lines]
            aa = sum(a*a for a, b in active)
            ab = sum(a*b for a, b in active)
            at = max(first, min(last, -ab/aa)) if aa else first
            for t in (first, last, at):
                euclidean.append((sum(max(a*t+b for a, b in values)**2 for values in axis_lines), t))
        if not euclidean:
            euclidean = [(sum(max(b for a, b in values)**2 for values in axis_lines), Q(0))]
        euclidean_sq, euclidean_t = min(euclidean)
        results.append({"name": body["name"], "minimum_axis_gap": axis_value, "axis_gap_at_t": axis_t,
                        "minimum_euclidean_aabb_distance_squared": euclidean_sq, "euclidean_at_t": euclidean_t,
                        "mover_coordinate_error_envelope": error, "obstacle_coordinate_error_envelope": other,
                        "source_sha256": body["source_sha256"]})
    return {"per_obstacle": results, "tightest_axis": min(results, key=lambda r: (r["minimum_axis_gap"], r["name"])) if results else None,
            "criterion": "minimum over t in [0,1] of maximum world-axis box gap; closed boundary allowed",
            "scope": "raw vertex-enclosing AABBs with stated coordinate envelopes; mathematical straight path, not animation"}


def _canonical_line(a, b, c):
    denominator = math.lcm(a.denominator, b.denominator, c.denominator)
    values = [int(x*denominator) for x in (a, b, c)]
    divisor = math.gcd(*values)
    if not divisor: return None
    values = [x//divisor for x in values]
    if next(x for x in values if x) < 0: values = [-x for x in values]
    return tuple(values)


def independent_optimum(mover, obstacles, domain=DOMAIN, preferred=PREFERRED, gap=GAP):
    """Full 2D arrangement from raw rectangle edges and corner sight lines.

    Boundary of {d: some t*d lies in an open forbidden rectangle} is contained
    in the rectangle's supporting edge lines and origin-to-corner lines. Extra
    lines refine this arrangement harmlessly. Every nearest feasible point is
    preferred itself, a vertex, or the orthogonal projection onto a feasible
    boundary fragment. Feasibility always uses raw time-interval intersection.
    """
    domain = tuple(tuple(map(q, interval)) for interval in domain)
    if len(domain) != 2 or any(a >= b for a, b in domain):
        raise ValueError("independent arrangement requires a nondegenerate closed rectangle")
    preferred = tuple(map(q, preferred))
    line_sources = defaultdict(list)
    def add_line(a, b, c, source):
        key = _canonical_line(q(a), q(b), q(c))
        if key is not None: line_sources[key].append(source)
    for k in range(2):
        for side, bound in enumerate(domain[k]): add_line(1 if k == 0 else 0, 1 if k == 1 else 0, -bound, ["domain", k, side])
    for body in obstacles:
        z = max(body["lower"][2]-mover["upper"][2], mover["lower"][2]-body["upper"][2], Q(0))
        if z >= gap: continue
        bounds = [(body["lower"][k]-mover["upper"][k]-gap, body["upper"][k]-mover["lower"][k]+gap) for k in range(2)]
        for k in range(2):
            for side, bound in enumerate(bounds[k]): add_line(1 if k == 0 else 0, 1 if k == 1 else 0, -bound, [body["name"], "raw_expanded_edge", k, side])
        for x, y in itertools.product(*bounds): add_line(y, -x, 0, [body["name"], "raw_corner_sight", x, y])
    lines = sorted(line_sources)
    def inside(p): return all(a <= x <= b for x, (a, b) in zip(p, domain))
    def feasible(p): return inside(p) and not path_intervals(mover, obstacles, p, gap)
    vertices = set()
    on_line = defaultdict(set)
    for first, second in itertools.combinations(lines, 2):
        a, b, c = first; d, e, f = second
        determinant = a*e-b*d
        if determinant:
            point = (Q(b*f-c*e, determinant), Q(c*d-a*f, determinant))
            if inside(point):
                vertices.add(point); on_line[first].add(point); on_line[second].add(point)
    candidates = {point for point in vertices if feasible(point)}
    if feasible(preferred): candidates.add(preferred)
    fragments = []
    for line in lines:
        ordered = sorted(on_line[line], key=lambda p: p[0] if line[1] else p[1])
        for first, last in zip(ordered, ordered[1:]):
            middle = tuple((a+b)/2 for a, b in zip(first, last))
            is_feasible = feasible(middle)
            fragment = {"line": line, "first": first, "last": last, "midpoint_feasible": is_feasible}
            if is_feasible:
                direction = sub(last, first)
                denominator = sum(x*x for x in direction)
                fraction = max(Q(0), min(Q(1), sum((x-a)*u for x, a, u in zip(preferred, first, direction))/denominator))
                projected = tuple(a+fraction*u for a, u in zip(first, direction))
                if not feasible(projected): raise AssertionError("arrangement fragment feasibility changed without a registered boundary")
                candidates.add(projected); fragment["projected_preferred"] = projected
            fragments.append(fragment)
    if not candidates: return {"status": "empty", "point": None, "objective": None}
    best = min(candidates, key=lambda p: (objective(p, preferred), p))
    return {"status": "optimal", "point": best, "objective": objective(best, preferred),
            "boundary_lines": [{"coefficients": line, "raw_sources": line_sources[line]} for line in lines],
            "arrangement_vertices": sorted(vertices), "fragments": fragments,
            "feasible_candidate_points": [{"point": p, "objective": objective(p, preferred)} for p in sorted(candidates)],
            "proof": "complete supporting-edge/corner-sight arrangement, exact fragment projections and raw open-time feasibility; objective ties lexicographic dx,dy"}


def analyze_scene(raw, task=None):
    start, cpu = time.perf_counter(), time.process_time()
    task = task or {}
    bodies = world_objects(raw)
    mover = next(body for body in bodies if body["name"] == task.get("mover_name", "N20"))
    domain = tuple(tuple(map(q, x)) for x in task.get("domain", DOMAIN))
    preferred, gap = tuple(map(q, task.get("preferred", PREFERRED))), q(task.get("gap", GAP))
    obstacles = [body for body in bodies if body is not mover]
    exclusions = swept_exclusions(bodies, mover, domain, gap)
    retained_names = {row["name"] for row in exclusions["retained"]}
    relevant = [body for body in obstacles if body["name"] in retained_names]
    geometry = {body["name"]: certify_box(body) for body in [mover, *relevant]}
    if not all(row["qualified"] for row in geometry.values()):
        return json_safe({"status": "unknown", "reason": "raw_nonexcluded_geometry_not_exact_native_axis_box", "geometry": geometry})
    preferred_intervals = path_intervals(mover, relevant, preferred, gap)
    preferred_endpoint_legal = all(max(max(body["lower"][k]-(mover["upper"][k]+(preferred[k] if k<2 else 0)),
                                             mover["lower"][k]+(preferred[k] if k<2 else 0)-body["upper"][k], Q(0))
                                         for k in range(3)) >= gap for body in obstacles)
    positive = tuple(map(q, task.get("positive_witness", POSITIVE)))
    optimum = independent_optimum(mover, relevant, domain, preferred, gap)
    if optimum["status"] != "optimal":
        return json_safe({"status": "fail", "reason": "empty_straight_reachable_domain", "geometry": geometry,
                          "exclusions": exclusions, "optimum": optimum, "preferred_intervals": preferred_intervals})
    deletions = {}
    for omitted in relevant:
        remaining = [body for body in relevant if body is not omitted]
        answer = independent_optimum(mover, remaining, domain, preferred, gap)
        violations = path_intervals(mover, obstacles, answer["point"], gap) if answer["point"] is not None else []
        deletions[omitted["name"]] = {"optimum": answer, "full_scene_violations": violations,
                                      "point_changes": answer["point"] != optimum["point"],
                                      "removed_obstacle_actually_blocks": any(x["object"] == omitted["name"] for x in violations)}
    positive_bad = path_intervals(mover, obstacles, positive, gap)
    control = {"preferred_endpoint_legal": preferred_endpoint_legal, "preferred_not_straight_reachable": bool(preferred_intervals),
               "origin_start_legal": not path_intervals(mover, obstacles, (Q(0),Q(0)), gap),
               "preferred_in_original_domain": all(lo <= x <= hi for x, (lo, hi) in zip(preferred, domain)),
               "positive_in_original_domain": all(lo <= x <= hi for x, (lo, hi) in zip(positive, domain)),
               "preferred_blocker_time_order": [row["object"] for row in preferred_intervals],
               "positive_witness_reachable": not positive_bad,
               "optimum_strictly_better_than_positive": optimum["objective"] < objective(positive, preferred),
               "all_deletions_change_point_and_fail_full_scene": all(x["point_changes"] and x["removed_obstacle_actually_blocks"] for x in deletions.values())}
    if task.get("expected_object_count") is not None: control["full_object_count"] = len(bodies) == task["expected_object_count"]
    if task.get("expected_excluded_count") is not None: control["expected_excluded_count"] = len(exclusions["excluded"]) == task["expected_excluded_count"]
    if task.get("expected_relevant") is not None: control["expected_relevant"] = retained_names == set(task["expected_relevant"])
    if task.get("expected_preferred_blocker_order") is not None:
        control["preferred_order_matches_frozen_contract"] = control["preferred_blocker_time_order"] == task["expected_preferred_blocker_order"]
    bool_checks = {k: v for k, v in control.items() if isinstance(v, bool)}
    return json_safe({"status": "pass" if all(bool_checks.values()) else "fail", "independent_candidate_imports": 0,
                      "source_identity": {body["name"]: body["source_sha256"] for body in bodies}, "geometry": geometry,
                      "exclusions": exclusions, "preferred_intervals": preferred_intervals, "controls": control,
                      "positive_witness": {"point": positive, "violations": positive_bad,
                                           "margin": path_margin(mover, obstacles, positive)},
                      "optimum": optimum, "optimum_margin": path_margin(mover, obstacles, optimum["point"]),
                      "deletion_controls": deletions, "wall_s": time.perf_counter()-start, "cpu_s": time.process_time()-cpu})


def path_certificate(raw, mover_name, displacement, clearance=GAP, *, mover_error=(Q(0),)*3, obstacle_errors=None):
    bodies = _bodies(raw)
    mover = next(x for x in bodies if x["name"] == mover_name)
    obstacles = [x for x in bodies if x is not mover]
    margin = path_margin(mover, obstacles, displacement, mover_error=mover_error, obstacle_errors=obstacle_errors)
    clearance = q(clearance)
    valid = margin["tightest_axis"] is None or margin["tightest_axis"]["minimum_axis_gap"] >= clearance
    return json_safe({"status": "pass" if valid else "fail", "clearance": clearance, "margin": margin,
                      "raw_open_forbidden_intervals_nominal": path_intervals(mover, obstacles, displacement, clearance),
                      "error_bound_policy": "constant coordinate-enclosing worst case, conservative over entire straight interpolation"})


def readback_certificate(before_raw, after_raw, exact_point, *, mover_name="N20", expected_displacement=None,
                         domain=DOMAIN, projection_limit=Q(1, 100000), minimum_clearance=Q(9, 10000)):
    before, after = world_objects(before_raw), world_objects(after_raw)
    old, new = {b["name"]: b for b in before}, {b["name"]: b for b in after}
    if set(old) != set(new): return {"status": "unknown", "reason": "full_scene_object_identity_set_changed"}
    a, b = old[mover_name], new[mover_name]
    immutable = {name: old[name]["source_sha256"] == new[name]["source_sha256"] for name in old if name != mover_name}
    topology = a["faces"] == b["faces"] and a["source_ids"] == b["source_ids"] and a["native_rows"] == b["native_rows"]
    if not topology or len(a["vertices"]) != len(b["vertices"]):
        return {"status": "unknown", "reason": "mover_native_row_or_topology_changed", "unchanged_obstacles": immutable}
    eval0, eval1 = a["raw"].get("evaluated", a["raw"]), b["raw"].get("evaluated", b["raw"])
    local0, local1 = eval0.get("vertices_local", eval0.get("vertices")), eval1.get("vertices_local", eval1.get("vertices"))
    matrix0, matrix1 = a["raw"].get("matrix_world"), b["raw"].get("matrix_world")
    rigid = None
    if all(x is not None for x in (local0, local1, matrix0, matrix1)):
        same_linear = all(q(matrix0[i][j]) == q(matrix1[i][j]) for i in range(4) for j in range(4) if j != 3 or i == 3)
        same_local = _digest(local0) == _digest(local1)
        delta = tuple((q(matrix1[i][3])-q(matrix0[i][3]))*a["scale_length"] for i in range(3))
        rigid = same_linear and same_local and delta[2] == 0
    elif expected_displacement is not None:
        delta = tuple(map(q, expected_displacement)) + ((Q(0),) if len(expected_displacement) == 2 else ())
    else:
        deltas = [sub(y, x) for x, y in zip(a["vertices"], b["vertices"])]
        delta = tuple((min(v[k] for v in deltas)+max(v[k] for v in deltas))/2 for k in range(3))
    residual = [sub(sub(y, x), delta) for x, y in zip(a["vertices"], b["vertices"])]
    error = tuple(max(abs(v[k]) for v in residual) for k in range(3))
    exact = tuple(map(q, exact_point))
    exact = exact + (Q(0),) if len(exact) == 2 else exact
    if len(exact) != 3 or exact[2] != 0:
        raise ValueError("exact target must be XY displacement with fixed zero Z")
    offset_sq = sum((x-y)**2 for x, y in zip(delta, exact))
    per_point_sq = max(sum((y[k]-x[k]-exact[k])**2 for k in range(3)) for x, y in zip(a["vertices"], b["vertices"]))
    expected = None if expected_displacement is None else tuple(map(q, expected_displacement))
    if expected is not None:
        expected = expected + (Q(0),) if len(expected) == 2 else expected
        if len(expected) != 3: raise ValueError("expected displacement must have two or three components")
    command_error_sq = None if expected is None else sum((x-y)**2 for x, y in zip(delta, expected))
    obstacles = [x for x in before if x["name"] != mover_name]
    margin = path_margin(a, obstacles, delta, mover_error=error)
    minimum = margin["tightest_axis"]["minimum_axis_gap"] if obstacles else None
    criteria = {"all_obstacle_source_geometry_unchanged": all(immutable.values()), "native_mover_rows_unchanged": topology,
                "native_local_and_linear_matrix_prove_rigid_XY_translation": rigid,
                "actual_translation_in_original_domain": all(lo <= x <= hi for x, (lo, hi) in zip(delta, domain)),
                "matrix_displacement_within_projection_limit": offset_sq <= q(projection_limit)**2,
                "every_actual_vertex_displacement_within_projection_limit": per_point_sq <= q(projection_limit)**2,
                "whole_straight_path_robust_clearance": minimum is None or minimum >= q(minimum_clearance)}
    return json_safe({"status": "fail" if False in criteria.values() else "unknown" if None in criteria.values() else "pass",
                      "checks": criteria, "actual_translation": delta, "exact_point": exact,
                      "matrix_offset_squared": offset_sq, "maximum_vertex_offset_squared": per_point_sq,
                      "expected_command_difference_squared": command_error_sq, "coordinate_residual_envelope": error,
                      "projection_limit": projection_limit, "minimum_validation_clearance": minimum_clearance,
                      "unchanged_obstacles": immutable, "robust_path_margin": margin,
                      "swept_exclusions_with_same_error": swept_exclusions(before, a, domain, q(minimum_clearance), mover_error=error),
                      "scope": "independent disk readback coordinates/native transforms; straight mathematical vertex interpolation, no animation assertion"})


def _synthetic_box(name, lower, upper):
    vertices = list(itertools.product(*zip(lower, upper)))
    # Outward triangles on the lexicographic eight-corner cube.
    faces = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
             (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return {"name": name, "vertices_world": vertices, "vertices_local": vertices, "triangles": faces,
            "matrix_world": [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]}


def self_test():
    raw = [_synthetic_box("m", (0,0,0), (1,1,1)), _synthetic_box("o", (2,0,0), (3,1,1))]
    bodies = world_objects(raw)
    assert all(certify_box(x)["qualified"] for x in bodies)
    zero_gap = forbidden_time_interval(bodies[0], bodies[1], (Q(4),Q(0)), Q(0))
    assert zero_gap["lower"] == Q(1,4) and zero_gap["upper"] == Q(3,4)
    interval = forbidden_time_interval(bodies[0], bodies[1], (Q(4),Q(0)), Q(1,4))
    assert interval["lower"] == Q(3,16) and interval["upper"] == Q(13,16)
    touching = forbidden_time_interval(bodies[0], bodies[1], (Q(3,4),Q(0)), Q(1,4))
    assert touching is None
    assert path_margin(bodies[0], bodies[1:], (Q(3,4),Q(0)))["tightest_axis"]["minimum_axis_gap"] == Q(1,4)
    # Preferred endpoint clears a blocker after crossing it. Nearest straight
    # reachable landing in a one-dimensional positive-X domain is exact 3/4.
    optimum = independent_optimum(bodies[0], bodies[1:], ((Q(0),Q(4)), (Q(-1,10),Q(1,10))), (Q(4),Q(0)), Q(1,4))
    assert optimum["point"] == (Q(3,4),Q(0))
    assert path_margin(bodies[0], bodies[1:], (Q(4),Q(0)))["tightest_axis"]["minimum_euclidean_aabb_distance_squared"] == 0
    after = json.loads(json.dumps(raw))
    for p in after[0]["vertices_world"]: p[0] = q(p[0]) + Q(1,2)
    after[0]["matrix_world"][0][3] = Q(1,2)
    report = readback_certificate(raw, after, (Q(1,2),Q(0)), mover_name="m", domain=((Q(0),Q(4)),(Q(-1),Q(1))))
    assert report["status"] == "pass"
    after[0]["vertices_world"][0][0] += Q(1,1000000)
    noisy = readback_certificate(raw, after, (Q(1,2),Q(0)), mover_name="m", domain=((Q(0),Q(4)),(Q(-1),Q(1))))
    assert noisy["status"] == "pass" and noisy["coordinate_residual_envelope"][0] == "1/1000000"
    return {"status": "pass", "synthetic_only": True,
            "checks": ["native exact box closure", "open time interval and allowed boundary", "independent arrangement nearest point",
                       "3D piecewise-linear/quadratic path minima", "rigid readback and conservative residual error"]}


if __name__ == "__main__":
    print(json.dumps(self_test(), ensure_ascii=False, allow_nan=False))
