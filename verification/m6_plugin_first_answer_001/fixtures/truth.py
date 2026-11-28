"""Native evaluated source oracle, independent of product observe and distance routines."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction as Q
import importlib.util
import itertools
import json
from pathlib import Path
from types import SimpleNamespace


def exact_points(obj):
    return [tuple(Q(component) for component in p) for p in obj["vertices_world"]]


def bounds(points):
    return [(min(coords), max(coords)) for coords in zip(*points)]


def box_lower(left, right):
    return sum(max(a-d, c-b, 0)**2 for (a,b),(c,d) in zip(left, right))


def result(squared, known, scored_names, total, method):
    if not known:
        raise ValueError("expected some measured or independently known geometry")
    best = min(known.values())
    champions = sorted(n for n, value in known.items() if value == best)
    if squared < best:
        raise ValueError("measured-scope aggregate exceeds its stated minimum")
    with localcontext() as ctx:
        ctx.prec = 110
        metres = (Decimal(squared.numerator)/Decimal(squared.denominator)).sqrt()
        mm = (metres*1000).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return {
        "distance_squared_m": str(squared), "exact_squared_m": str(squared),
        "distance_m": float(metres), "reported_m": float(metres),
        "display_mm": str(mm), "rounded_mm": str(mm),
        "best_known_all": champions, "nearest_all": champions,
        "directory_other_objects": total, "expected_other_objects": total,
        "coverage_total": total, "unknown_names": [],
        "proved_scope_names": sorted(scored_names), "truth_method": method,
    }


def parallel_xy(case, objects):
    target = case["target"]
    z, footprint = {}, None
    for name, obj in objects.items():
        points = exact_points(obj)
        if len(points) != 3 or obj["triangles"] != [[0, 1, 2]] or len({p[2] for p in points}) != 1:
            raise ValueError("X case is not one flat native triangle per object")
        shape = sorted(p[:2] for p in points)
        a, b, c = shape
        if (b[0]-a[0])*(c[1]-a[1]) == (b[1]-a[1])*(c[0]-a[0]):
            raise ValueError("X primitive is degenerate")
        if footprint is None:
            footprint = shape
        elif footprint != shape:
            raise ValueError("the common projection is missing")
        z[name] = points[0][2]
    known = {n: (h-z[target])**2 for n, h in z.items() if n != target}
    return {"focal": target, **result(min(known.values()), known, known, len(known),
            "All reopened native triangles have identical nondegenerate XY projection, so the squared Z gap is both a bound and attained at matching projected vertices."),
            "all_pair_squared_gaps": {n:str(v) for n, v in known.items()}}


def box_faces(points, faces):
    box = bounds(points)
    if any(lo >= hi for lo, hi in box) or len(points) != 8 or set(points) != set(itertools.product(*box)):
        raise ValueError("local geometry is not a genuine closed cuboid")
    faces_by_side = {}
    for face in faces:
        triangle = [points[i] for i in face]
        plane, = [(axis, side) for axis, pair in enumerate(box) for side in pair
                  if all(p[axis] == side for p in triangle)]
        faces_by_side.setdefault(plane, []).append(set(triangle))
    if len(faces_by_side) != 6:
        raise ValueError("box face missing")
    for (axis, _), parts in faces_by_side.items():
        left, right = parts
        common = tuple(left & right)
        transverse = [index for index in range(3) if index != axis]
        if (len(left) != 3 or len(right) != 3 or len(left | right) != 4 or len(common) != 2
                or any(common[0][k] == common[1][k] for k in transverse)):
            raise ValueError("two source triangles do not tile the box side")
    return box


def local_cuboid(objects):
    shapes = {n: box_faces(exact_points(r), r["triangles"]) for n,r in objects.items()}
    all_yz = [tuple(box[1:]) for box in shapes.values()]
    centers = {name: sum(box[0])/2 for name, box in shapes.items()}
    if len(set(centers.values())) != len(shapes) or len(set(all_yz)) != 1:
        raise ValueError("rightmost local referent is not uniquely proven")
    strict_order = sorted(centers, key=centers.get)
    # Separation as well as center ordering eliminates right-edge ambiguity.
    if any(shapes[a][0][1] >= shapes[b][0][0] for a,b in zip(strict_order, strict_order[1:])):
        raise ValueError("local row boxes are not strictly ordered")
    target = strict_order[-1]
    known = {n: box_lower(shapes[target], box) for n, box in shapes.items() if n != target}
    return {"focal": target, **result(min(known.values()), known, known, len(known),
             "The disjoint X intervals and identical YZ rectangle make the AABB separation both a lower and attained surface bound."),
            "local_referent": {"rule": "strictly rightmost box along world X; both center and maximum extent agree",
                               "world_x_order": strict_order, "world_x_centers_m": {n:str(v) for n,v in centers.items()}},
            "resolved_target_name_from_geometry": target,
            "all_pair_squared_gaps": {n:str(v) for n,v in known.items()}}


def partial(case, objects):
    target = case["target"]
    points = {n: exact_points(r) for n,r in objects.items()}
    tangent = lambda tri: frozenset((x-y,z) for x,y,z in tri)
    focal = points[target]
    need_tangent = tangent(focal)
    s0, = {x+y for x,y,_ in focal}
    distances, unknown, counts = {}, [], {}
    for name, vertices in points.items():
        if name == target:
            continue
        faces = objects[name]["triangles"]
        counts[name] = len(faces)
        s, = {x+y for x,y,_ in vertices}
        if not any(tangent(vertices[i] for i in face) == need_tangent for face in faces):
            raise ValueError("no attained tangent-space witness for the plane gap")
        distances[name] = (s-s0)**2 / 2
        if len(faces) + len(objects[target]["triangles"]) > 4096:
            unknown.append(name)
    known = {n: dist for n, dist in distances.items() if n not in unknown}
    if len(unknown) != 1 or min(distances.values()) >= min(known.values()) or min(known.values()) <= 0:
        raise ValueError("unknown control does not alter the true result")
    score = result(min(known.values()), known, distances, len(distances),
                   "The plane normal is (1,1,0). Every triangle is on a constant x+y plane, with a matching tangent footprint attaining the derived squared gap. Real ordinary route qualification must separately verify the original face-budget refusal.")
    score.update(focal=target, nearest_all=[], unknown_names=unknown, expected_status="partial",
                 unresolved=unknown, expected_unknown_reason="surface_geometry_work_limit",
                 true_unknown_could_change_winner=True,
                 exact_true_global_squared_m=str(min(distances.values())), exact_known_best_squared_m=str(min(known.values())),
                 source_triangle_counts=counts, all_pair_squared_gaps={n:str(v) for n,v in distances.items()})
    return score


def verified_assembly(scene, plan):
    old = json.loads(Path(plan["assembly_original_native"]["path"]).read_bytes())
    if old["source"]["asset_sha256"] != plan["assembly_source"]["sha256"]:
        raise ValueError("historical independent source hash differs")
    archive = {r["name"]:r for r in old["objects"]}
    current = scene["objects"]
    if set(archive) != set(current):
        raise ValueError("saved assembly directory drift")
    for name, row in current.items():
        before = archive[name]
        e = before["evaluated"]
        if (before["matrix_world"] != row["matrix_world"] or e["vertices_local"] != row["vertices_local"]
                or e["triangles"] != row["triangles"] or e["vertices_world_m"] != row["vertices_world"]
                or not row["visible"]):
            raise ValueError("saved assembly's independent native world source drift: " + name)
    return current


def assembly(case, scene, plan):
    objects = verified_assembly(scene, plan)
    spec = importlib.util.spec_from_file_location("independent_triangle_oracle", plan["independent_oracle"]["path"])
    oracle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(oracle)
    points = {n: exact_points(r) for n,r in objects.items()}
    boxes = {n: bounds(v) for n,v in points.items()}
    models = {n: SimpleNamespace(vertices=points[n], faces=objects[n]["triangles"]) for n in points}
    target = case["target"]
    candidates = sorted((box_lower(boxes[target], box), name) for name,box in boxes.items() if name != target)
    best, solved, proof = None, {}, {}
    for lower, name in candidates:
        if best is not None and lower > best:
            proof[name] = {"exact_squared_object_bound_m": str(lower), "current_exact_incumbent_m2": str(best),
                           "status": "strict_farther_native_AABB_bound"}
            continue
        actual = oracle.exhaustive(models[target], models[name])
        value = actual["distance_squared"]
        solved[name] = value
        proof[name] = {"exact_pair_squared_m":str(value), "status":"independent_exact_native_triangle_enumeration",
                       "native_pair_triangles":actual["full_pair_count"], "exact_feature_pairs":actual["exact_feature_pairs"],
                       "strict_triangle_bounds":actual["independent_AABB_proved_pairs"],
                       "attained_native_witness_m":[[str(v) for v in p] for p in actual["one_independent_witness"]],
                       "native_input_pair":list(actual["input_pair"])}
        best = value if best is None else min(best, value)
    if best is None or len(proof) != len(objects)-1:
        raise ValueError("incomplete assembly proof")
    return {"focal": target, **result(best, solved, proof, len(objects)-1,
        "Prior B02 native source arrays are independently byte-value matched. An independent exhaustive Fraction primitive oracle finds and attains the minimum for every potentially competitive object pair. All other objects are excluded by strict exact AABB lower bounds."),
        "independent_candidate_checks": proof, "geometry_matches_approved_assembly": True}


def evaluate(case, scene, plan):
    objects = scene["objects"]
    if any(not r["visible"] for r in objects.values()):
        raise ValueError("hidden fixture geometry could change the public denominator")
    if case["family"] == "X":
        return parallel_xy(case, objects)
    if case["family"] == "Y":
        return assembly(case, scene, plan)
    if case["kind"] == "local":
        return local_cuboid(objects)
    if case["kind"] == "partial":
        return partial(case, objects)
    raise ValueError("invalid exact fixture variant")
