"""Independent evaluated-mesh scoring for registered sheet contact at frozen times."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage095 import RAW, mesh_rows, pin, save
from render095 import arrays, pose_hash


EDGES = ((0, 1), (1, 2), (2, 0))
EPS_METRES = 1.e-7
EPS_BARYCENTRIC = 1.e-5
NEAR_MM = 1.


def crossing(source, target):
    """Independent Möller–Trumbore finite-edge test with an explicit strict margin."""
    u, v = target[1] - target[0], target[2] - target[0]
    n = np.cross(u, v)
    length = np.linalg.norm(n)
    if length < 1.e-15:
        return []
    signed = (source - target[0]) @ (n / length)
    hits = []
    for edge in EDGES:
        i, j = edge
        if max(signed[i], signed[j]) <= EPS_METRES or min(signed[i], signed[j]) >= -EPS_METRES:
            continue
        direction = source[j] - source[i]
        p = np.cross(direction, v)
        determinant = float(u @ p)
        if abs(determinant) <= 1.e-18:
            continue
        w = source[i] - target[0]
        first = (w @ p) / determinant
        q = np.cross(w, u)
        second = (direction @ q) / determinant
        t = (v @ q) / determinant
        target_bary = np.array([1. - first - second, first, second])
        if target_bary.min() <= EPS_BARYCENTRIC or not 0. < t < 1.:
            continue
        point = source[i] + t * direction
        hits.append({"edge": list(edge), "t": float(t), "barycentric": target_bary.tolist(),
                     "world_m": point.tolist(), "endpoint_signed_mm": (1000 * signed[[i, j]]).tolist(),
                     "point_residual_m": float(np.linalg.norm(point - target_bary @ target))})
    return hits


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def point_segment(p, a, b):
    direction = b - a
    t = np.clip(dot(p-a, direction) / np.maximum(dot(direction, direction), 1.e-30), 0., 1.)
    delta = p - (a + t[:, None] * direction)
    return dot(delta, delta)


def point_triangle(p, a, b, c):
    u, v, d = b - a, c - a, p - a
    uu, vv, uv = dot(u, u), dot(v, v), dot(u, v)
    det = np.maximum(uu * vv - uv * uv, 1.e-30)
    x = (vv * dot(d, u) - uv * dot(d, v)) / det
    y = (uu * dot(d, v) - uv * dot(d, u)) / det
    residual = d - x[:, None] * u - y[:, None] * v
    inside = (x >= 0.) & (y >= 0.) & (x + y <= 1.)
    return np.minimum.reduce((np.where(inside, dot(residual, residual), np.inf), point_segment(p, a, b),
                              point_segment(p, b, c), point_segment(p, c, a)))


def edge_distance(a, b, c, d):
    u, v, offset = b - a, d - c, a - c
    uu, vv, uv, uw, vw = dot(u, u), dot(v, v), dot(u, v), dot(u, offset), dot(v, offset)
    determinant = uu * vv - uv * uv
    divide = np.maximum(determinant, 1.e-30)
    s = (uv * vw - vv * uw) / divide
    t = (uu * vw - uv * uw) / divide
    delta = offset + s[:, None] * u - t[:, None] * v
    inside = (determinant > 1.e-30) & (s >= 0.) & (s <= 1.) & (t >= 0.) & (t <= 1.)
    return np.minimum.reduce((np.where(inside, dot(delta, delta), np.inf), point_segment(a, c, d),
                              point_segment(b, c, d), point_segment(c, a, b), point_segment(d, a, b)))


def squared_gaps(a, b):
    alo, ahi, blo, bhi = a.min(axis=1), a.max(axis=1), b.min(axis=1), b.max(axis=1)
    signed = np.maximum(alo[:, None, :] - bhi[None, :, :], blo[None, :, :] - ahi[:, None, :])
    signed = np.maximum(signed, 0.)
    return dot(signed, signed)


def min_distances(a, b):
    a0, a1, a2, b0, b1, b2 = (*a.transpose(1, 0, 2), *b.transpose(1, 0, 2))
    tests = [point_triangle(p, b0, b1, b2) for p in (a0, a1, a2)]
    tests += [point_triangle(p, a0, a1, a2) for p in (b0, b1, b2)]
    for i, j in EDGES:
        for k, l in EDGES:
            tests.append(edge_distance(a[:, i], a[:, j], b[:, k], b[:, l]))
    return np.minimum.reduce(tests)


def upper_separation_bound(a, b):
    # A known point on each triangle is a legitimate upper bound. Use the
    # nearest vertex on the opposite registered surface to tighten it.
    flat = b.reshape(-1, 3)
    rows = np.arange(len(flat)).reshape(-1, 3)
    tree = BVHTree.FromPolygons(flat.tolist(), rows.tolist(), all_triangles=True)
    possible = []
    for point in a.reshape(-1, 3):
        closest, _, _, _ = tree.find_nearest(Vector(point))
        if closest is not None:
            possible.append(np.linalg.norm(point - np.asarray(closest)))
    return min(possible) + 2.e-6


def score(a, b, authority, scene, graph, views):
    bounds = squared_gaps(a, b)
    pairs = np.argwhere(bounds <= EPS_METRES ** 2)
    crosses = []
    for i, j in pairs:
        directions = (crossing(a[i], b[j]), crossing(b[j], a[i]))
        if not any(directions):
            continue
        hits = [{"edge_owner": role, **row} for role, values in zip(("sleeve", "arm"), directions, strict=True)
                for row in values]
        row = {"sleeve_triangle": int(authority["sleeve_rows"][i]), "arm_triangle": int(authority["arm_rows"][j]),
               "sleeve_polygon": int(authority["sleeve_polygons"][i]), "arm_polygon": int(authority["arm_polygons"][j]),
               "edge_proofs": hits}
        for hit in hits:
            point = Vector(hit["world_m"])
            visibility = {}
            for name, camera in views.items():
                camera_world = Matrix(camera["world_camera"])
                back = camera_world.col[2].xyz.normalized()
                depth = (camera_world.translation-point).dot(back)
                yes, first, _, polygon, obj, _ = scene.ray_cast(graph, point + depth * back, -back, distance=depth + .01)
                visibility[name] = {"first_object": obj.original.name if yes else None,
                                    "first_polygon": polygon if yes else None,
                                    "millimetres_ahead": (point - first).dot(-back) * 1000 if yes else None,
                                    "witness_point_geometrically_first": bool(yes and (point-first).length <= 1.e-5)}
            hit["actual_camera_first_layer"] = visibility
        crosses.append(row)
    if crosses:
        return {"pair_count": len(bounds.ravel()), "aabb_possible_exact": len(pairs), "strict_crossings": crosses,
                "distance_mm": 0., "classification": "strict_crossing"}
    bound = max(NEAR_MM * .001, upper_separation_bound(a, b))
    candidates = np.argwhere(bounds <= bound ** 2)
    ia, ib = candidates.T
    distances = min_distances(a[ia], b[ib])
    where = int(np.argmin(distances))
    min_gap = float(np.sqrt(distances[where]) * 1000.)
    i, j = candidates[where]
    return {"pair_count": int(bounds.size), "aabb_possible_exact": len(pairs),
            "distance_candidates": len(candidates), "strict_crossings": [], "distance_mm": min_gap,
            "minimum_sleeve_triangle": int(authority["sleeve_rows"][i]),
            "minimum_arm_triangle": int(authority["arm_rows"][j]),
            "classification": "touching" if min_gap <= 1.e-8 else "near" if min_gap <= NEAR_MM else "separated"}


def case_score(entry, output):
    path = Path(entry["blend"]["path"])
    assert pin(path) == entry["blend"] and pin(Path(entry["registration"]["path"])) == entry["registration"]
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    with np.load(entry["registration"]["path"], allow_pickle=False) as npz:
        registry = {key: npz[key] for key in npz.files}
    subjects = {role: scene.objects[name] for role, name in entry["objects"].items()}
    identity = {}
    sample_data = {}
    for frame in entry["schedule"]:
        sample_start = time.perf_counter_ns()
        scene.frame_set(int(frame), subframe=frame - int(frame))
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        evaluations = {role: skin.evaluated_get(graph) for role, skin in subjects.items()}
        native_data = {}
        parts = []
        for role, actor in evaluations.items():
            tris, polys = mesh_rows(actor.data)
            selected = registry[role + "_rows"]
            assert np.array_equal(tris[selected], registry[role + "_triangles"])
            assert np.array_equal(polys[selected], registry[role + "_polygons"])
            local, world = arrays(actor)
            world = local.astype(np.float64) @ world[:3, :3].T + world[:3, 3]
            native_data[role + "_points"] = world
            parts.append(world[tris[selected]])
        frame_digest = pose_hash(entry, {actor.original.name: actor for actor in evaluations.values()})
        photo_roles = entry["photos"].get(str(frame), {}).values()
        assert all(frame_digest == image["pose_sha256"] for image in photo_roles)
        receipt = score(*parts, registry, scene, graph, entry["views"])
        receipt.update(pose_sha256=frame_digest, elapsed_ns=time.perf_counter_ns() - sample_start)
        sample_data[str(frame)] = receipt
        for role, points in native_data.items():
            identity[f"{role}_{str(frame)}"] = points
    with (output / "WORLD_ARRAYS.npz").open("xb") as out:
        np.savez_compressed(out, **identity, **registry)
    assert pin(path) == entry["blend"]
    return {"source": entry["blend"], "registration": entry["registration"], "frames": sample_data,
            "world_arrays": pin(output / "WORLD_ARRAYS.npz")}


def main(release, out):
    manifest = release / "PUBLIC.json"
    specs = json.loads(manifest.read_bytes())
    out.mkdir()
    start = time.perf_counter_ns()
    results = {}
    for name, entry in specs["cases"].items():
        leaf = out / name
        leaf.mkdir()
        results[name] = case_score(entry, leaf)
        save(leaf / "SCORE.json", results[name])
    save(out / "ORACLE.json", {"input": pin(manifest), "cases": results,
                              "independent_wall_ns": time.perf_counter_ns() - start,
                              "scope": "Frozen sampling only; native open sheets with no assumed thickness."})


if __name__ == "__main__":
    release, out = (Path(arg).resolve() for arg in sys.argv[sys.argv.index("--") + 1:])
    assert release.parent == RAW.resolve() and out.parent == RAW.resolve()
    main(release, out)
