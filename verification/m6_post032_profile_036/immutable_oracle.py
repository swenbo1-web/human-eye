"""Independent immutable-worldmesh certificate replay for 036.

No product/native solver or Blender is imported.  Exact Fraction arithmetic
replays every support lower bound and attained face upper bound, and the frozen
independent closed-prism proof is re-executed on actual arrays.  Yanyite uses a
separate full-Cube shape/inside-point proof, not product distance output.
"""
from __future__ import annotations

from fractions import Fraction as Q
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import time

HERE = Path(__file__).resolve().parent


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    out = importlib.util.module_from_spec(spec)
    sys.modules[name] = out
    spec.loader.exec_module(out)
    return out


inputs = module("_036_input_binding", HERE / "inputs.py")


def point(row):
    return tuple(Q(v) for v in row)


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def fraction(encoded):
    assert len(encoded) == 2 and type(encoded[0]) is int and type(encoded[1]) is int
    return Q(*encoded)


def same_float(a, b):
    return struct.pack("<d", a) == struct.pack("<d", b)


def barycentric(p, triangle):
    a, b, c = triangle
    v0, v1, v2 = sub(b, a), sub(c, a), sub(p, a)
    normal = cross(v0, v1)
    if dot(normal, v2) != 0:
        return None
    aa, ab, bb = dot(v0, v0), dot(v0, v1), dot(v1, v1)
    den = aa*bb-ab*ab
    if not den:
        return None
    u = (bb*dot(v2, v0)-ab*dot(v2, v1))/den
    v = (aa*dot(v2, v1)-ab*dot(v2, v0))/den
    weights = (1-u-v, u, v)
    return weights if min(weights) >= 0 else None


def replay_pair(left, right, cert):
    assert cert["left_geometry_sha256"] == left["geometry_sha256"]
    assert cert["right_geometry_sha256"] == right["geometry_sha256"]
    assert (cert["target"], cert["candidate"]) == (left["id"], right["id"])
    normal = tuple(map(fraction, cert["support_normal"]))
    norm2 = dot(normal, normal)
    assert norm2 > 0 and norm2 == fraction(cert["normal_squared"])
    pa = [dot(normal, point(p)) for p in left["world"]]
    pb = [dot(normal, point(p)) for p in right["world"]]
    gap = min(pb)-max(pa)
    assert gap > 0 and gap == fraction(cert["support_gap"])
    assert pa[cert["support_vertex_a"]] == max(pa)
    assert pb[cert["support_vertex_b"]] == min(pb)
    lower_sq = gap*gap/norm2
    witness = cert["witness"]
    pts = []
    for side, source in (("a", left), ("b", right)):
        triangle = source["faces"][witness["triangle_"+side]]
        weights = tuple(map(fraction, witness["barycentric_"+side]))
        assert min(weights) >= 0 and sum(weights) == 1
        p = tuple(sum(weights[j]*Q(source["world"][triangle[j]][k]) for j in range(3)) for k in range(3))
        assert all(same_float(float(a), b) for a, b in zip(p, witness["point_"+side+"_world_m"]))
        pts.append(p)
    upper_sq = dot(sub(pts[1], pts[0]), sub(pts[1], pts[0]))
    assert upper_sq == fraction(witness["squared_distance"]) and upper_sq >= lower_sq
    lo, hi = cert["distance_lower_m"], cert["distance_upper_m"]
    assert math.isfinite(lo) and math.isfinite(hi) and 0 <= lo <= hi
    assert Q(lo)**2 <= lower_sq <= upper_sq <= Q(hi)**2
    assert hi-lo <= 1e-6 and cert["surface_distance_qualified"]
    return {"target": left["id"], "candidate": right["id"], "lower_m": lo, "upper_m": hi,
            "lower_sq_exact": str(lower_sq), "attained_upper_sq_exact": str(upper_sq),
            "support_vertices_checked": len(pa)+len(pb), "native_face_witness": [witness["triangle_a"], witness["triangle_b"]]}


def replay_snapshot(raw, cert, frozen, solid_cache):
    assert inputs.digest(raw) == cert["snapshot_geometry_sha256"]
    meshes = [frozen.mesh(o) for o in raw["objects"]]
    table = {m["id"]: m for m in meshes}
    assert len(table) == len(meshes)
    target = table[raw["target_id"]]
    assert len(cert["pairs"]) == len(meshes)-1
    assert {p["candidate"] for p in cert["pairs"]} == set(table)-{target["id"]}
    rows = []
    for p in cert["pairs"]:
        candidate = table[p["candidate"]]
        rows.append(replay_pair(target, candidate, p))
        for label, source in (("target", target), ("candidate", candidate)):
            key = source["geometry_sha256"]
            if key not in solid_cache:
                solid_cache[key] = frozen.prism_qualification(source["local"], source["faces"], source["world"], source["matrix"])
            assert solid_cache[key] == p["solid_qualification"][label], (raw["id"], p["candidate"], label)
        qualified = all(p["solid_qualification"][label]["qualified"] for label in ("target", "candidate"))
        assert p["relation_qualified"] == qualified
        if qualified:
            assert p["solid_relation"] == "separated"
    best = min(rows, key=lambda p: p["upper_m"])
    possible = [p["candidate"] for p in rows if p["lower_m"] <= best["upper_m"]]
    expected = cert["global_nearest_unsigned"]
    assert possible == [best["candidate"]] == expected["nearest_ids"]
    assert expected["complete"] and expected["possible_nearest_ids"] == possible
    assert same_float(expected["distance_lower_m"], min(p["lower_m"] for p in rows))
    assert same_float(expected["distance_upper_m"], best["upper_m"])
    return {"id": raw["id"], "status": "pass", "directory_objects": len(meshes),
        "candidate_count": len(rows), "support_and_attained_face_intervals_replayed": len(rows),
        "relations_qualified": sum(bool(p["relation_qualified"]) for p in cert["pairs"]),
        "winner_logical_id": best["candidate"], "winner_name": table[best["candidate"]]["name"],
        "distance_lower_m": expected["distance_lower_m"], "distance_upper_m": expected["distance_upper_m"],
        "pair_rows": rows,
        "scope": "all actual candidate vertices and actual face witnesses; exact global unsigned-distance enclosure and strictly unique winner; not an exact canonical minimum-face oracle"}


def cube_shape(raw):
    vertices = [point(p) for p in raw["evaluated"]["vertices_world_m"]]
    faces = raw["evaluated"]["triangles"]
    assert len(vertices) == 8 and len(set(vertices)) == 8 and len(faces) == 12
    assert set(vertices) == {(Q(x), Q(y), Q(z)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)}
    groups = {}
    for index, face in enumerate(faces):
        tri = [vertices[i] for i in face]
        assert len(set(face)) == 3
        planes = [(axis, side) for axis in range(3) for side in (-1, 1) if all(p[axis] == side for p in tri)]
        assert len(planes) == 1
        groups.setdefault(planes[0], []).append((index, set(tri)))
    assert len(groups) == 6
    for (axis, side), pairs in groups.items():
        assert len(pairs) == 2
        assert len(pairs[0][1] | pairs[1][1]) == 4
        diagonal = pairs[0][1] & pairs[1][1]
        assert len(diagonal) == 2
        a, b = diagonal
        assert all(a[k] == -b[k] for k in range(3) if k != axis), "corner_diagonal_covers_entire_square"
    return vertices, faces, {"status": "pass", "square_faces": 6, "native_triangles": 12,
        "method": "all eight exact +/-1 corners and each complete square is its two corner-diagonal triangles"}


def yanyite(case):
    raw = inputs.read(inputs.checked(case["snapshot"]))
    yb = inputs.read(inputs.checked(case["rebound_YB_snapshot"]))
    assert inputs.geometry(raw) == inputs.geometry(yb) == case["directory"]
    objects = {o["name"]: o for o in raw["objects"]}
    target = objects[case["target"]]["evaluated"]
    vertices = [point(p) for p in target["vertices_world_m"]]
    cube_vertices, cube_faces, shape = cube_shape(objects[case["reference"]])
    results = []
    for label in ("high", "low"):
        region = case["regions"][label]
        lower, upper = (point(region["box_m"][k]) for k in ("min", "max"))
        inside = [all(a <= p[k] <= b for k, (a, b) in enumerate(zip(lower, upper))) for p in vertices]
        selected = [i for i, f in enumerate(target["triangles"]) if all(inside[v] for v in f)]
        assert selected == region["triangle_ids"] and len(selected) == region["triangle_count"]
        selected_vertices = sorted({v for i in selected for v in target["triangles"][i]})
        assert all(-1 < vertices[v][axis] < 1 for v in selected_vertices for axis in range(3))
        candidates = [(1-sign*vertices[v][axis], v, axis, sign)
                      for v in selected_vertices for axis in range(3) for sign in (-1, 1)]
        gap = min(row[0] for row in candidates)
        attaining = [r for r in candidates if r[0] == gap]
        assert len(attaining) == 1, "unique_closest_source_vertex_and_Cube_plane"
        _, source_vertex, axis, sign = attaining[0]
        p = vertices[source_vertex]
        q = tuple(Q(sign) if k == axis else p[k] for k in range(3))
        target_rows = [i for i in selected if source_vertex in target["triangles"][i]]
        cube_rows = [i for i, f in enumerate(cube_faces) if barycentric(q, [cube_vertices[v] for v in f]) is not None]
        all_pairs = [[i, j] for i in target_rows for j in cube_rows]
        independent = inputs.read(inputs.checked(case["independent_full_Fraction_truth"][label]))["oracle"]
        assert gap > 0 and gap*gap == Q(independent["distance_squared"])
        assert all_pairs == independent["native_minimizing_pairs"]
        assert min(all_pairs) == independent["canonical_native_triangle_rows"]
        assert same_float(float(gap), independent["correctly_rounded_distance_m"])
        expected_witness = tuple(tuple(Q(v) for v in side) for side in independent["one_independent_witness"])
        assert (p, q) == expected_witness
        assert independent["exact_feature_pairs"] == len(selected)*12 == independent["full_pair_count"]
        results.append({"label": label, "status": "pass", "source_rows": len(selected),
            "source_vertices": len(selected_vertices), "distance_squared_exact": str(gap*gap),
            "distance_exact_m": str(gap), "distance_m": float(gap), "source_vertex": source_vertex,
            "canonical_native_triangle_rows": min(all_pairs), "all_minimizing_native_pairs": all_pairs,
            "points_exact": [[str(v) for v in side] for side in (p, q)],
            "reused_full_independent_feature_pairs": independent["exact_feature_pairs"],
            "new_exact_triangle_solver_calls": 0,
            "proof": "all selected triangles remain strictly inside complete Cube; boundary distance minimum is minimum of six affine signed plane gaps, attained at a selected vertex; unique extremal vertex gives complete native-pair membership and canonical rows"})
    return {"status": "pass", "full_original_triangles": len(target["triangles"]), "Cube_shape": shape,
            "B1_vs_YB_vs035_exact_world_native_matrix_binding": True, "regions": results}


def verify():
    start, cpu = time.perf_counter(), time.process_time()
    manifest = inputs.load()
    frozen = module("_036_frozen_independent_prism", inputs.checked(manifest["frozen_independent_oracle_source"]))
    reference = inputs.read(inputs.checked(manifest["historical_oracle"]))
    rows = {r["id"]: r for r in reference["snapshots"]}
    cache, replayed = {}, []
    for name in ("D48", "G60_D12", "T0", "T3", "T6"):
        raw = inputs.read(inputs.checked(manifest["archive_refs"]["fixtures/"+name+".json"]))
        replayed.append(replay_snapshot(raw, rows[name], frozen, cache))
    source_refs = {"input_module": inputs.artifact(inputs.__file__), "oracle_module": inputs.artifact(__file__),
                   "manifest": inputs.artifact(inputs.MANIFEST), "independent_prism_source": manifest["frozen_independent_oracle_source"],
                   "historical_oracle": manifest["historical_oracle"]}
    result = {"schema": "m6-036-immutable-independent-oracle-v1", "status": "pass", "sources": source_refs,
        "snapshots": replayed, "unique_actual_closed_prisms_rechecked": len(cache),
        "Yanyite": yanyite(manifest["cases"]["Yanyite"]),
        "wall_s": time.perf_counter()-start, "CPU_s": time.process_time()-cpu,
        "new_Blender_runs": 0, "product_queries": 0, "fixture_generation": 0,
        "limits": ["D48/G60 certify a narrow enclosing distance interval, not an exact canonical global closest-face representative",
                   "closed-solid qualification applies only to actually verified rectilinear-prism structures",
                   "historical T3 is a captured numeric pose state, not proof of an existing saved edited .blend",
                   "offline QA is excluded from business timing and does not prepopulate product caches"]}
    path = HERE / "private/inputs/QA.json"
    return inputs.save(path, result)


if __name__ == "__main__":
    print(json.dumps(verify(), ensure_ascii=False))
