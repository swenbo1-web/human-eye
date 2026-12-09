"""Independent native finite-triangle and single precision rounding checks for 098."""
from fractions import Fraction
from itertools import product
from pathlib import Path
import json
import math
import os
import sys
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(VERIFY / "m6_plugin_garment_repair_fixed_cloth_097" / "fixture"))
from score097 import open_asset, set_frame, check_parts, digest_array, pin, save
from stage096 import arrays

ORACLE097 = Path("D:/HumanEye/runs/M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097/fixture/ORACLE_PLAN.json")
ORACLE097_SHA = "09cf9b2726215eef3074a8732c00a39c972457e264c53fa9fbbf3090daf96ec5"
EDGES = ((0, 1), (1, 2), (2, 0))


def determinant(a, b, c, p):
    u, v, w = [[end[i] - a[i] for i in range(3)] for end in (b, c, p)]
    return ((u[1]*v[2]-u[2]*v[1])*w[0] +
            (u[2]*v[0]-u[0]*v[2])*w[1] +
            (u[0]*v[1]-u[1]*v[0])*w[2])


def sign(x):
    return (x > 0) - (x < 0)


def exact_points(points):
    grid = max(float(m).as_integer_ratio()[1] for m in points.flat)
    return [[int(float(value) * grid) for value in point] for point in points]


def candidate_geometry(points, reg):
    slicer = [reg[part + "_triangles"] for part in ("sleeve", "arm")]
    sides = [points[p] for p in slicer]
    # On this exact source both roles use the same invertible Blender world transform.
    # Working in local coordinates gives an exact AABB superset of intersections.
    sleeves, arms = sides
    low, high = sleeves.min(axis=1), sleeves.max(axis=1)
    left, right = arms.min(axis=1), arms.max(axis=1)
    eligible = np.ones((len(sleeves), len(arms)), dtype=bool)
    for i in range(3):
        eligible &= (low[:, None, i] <= right[None, :, i]) & (left[None, :, i] <= high[:, None, i])
    return np.argwhere(eligible), slicer


def interior_edge(verts, source, target):
    a, b, c = (verts[i] for i in target)
    results = []
    for j, k in EDGES:
        p, q = (verts[source[i]] for i in (j, k))
        start, end = determinant(a, b, c, p), determinant(a, b, c, q)
        if start * end >= 0:
            continue
        in_face = [determinant(p, q, verts[target[e]], verts[target[f]]) for e, f in EDGES]
        if all(x > 0 for x in in_face) or all(x < 0 for x in in_face):
            results.append({"edge_ids": [int(source[j]), int(source[k])],
                            "face_ids": list(map(int, target)),
                            "plane_side_signs": [sign(start), sign(end)],
                            "line_edge_signs": list(map(sign, in_face)),
                            "edge_parameter_exact": str(Fraction(start, start - end))})
    return results


def exhaustive_finite(points, reg):
    pairs, sides = candidate_geometry(points, reg)
    if not len(pairs):
        return [], 0
    exact = {}
    indices = np.unique(np.concatenate([sides[0][pairs[:, 0]].ravel(), sides[1][pairs[:, 1]].ravel()]))
    raw = exact_points(points[indices])
    for i, p in zip(indices, raw, strict=True):
        exact[int(i)] = p
    crossings = []
    for a, b in pairs:
        p, q = sides[0][a], sides[1][b]
        cuts = interior_edge(exact, p, q) + interior_edge(exact, q, p)
        if cuts:
            crossings.append({"triangle_rows": [int(reg["sleeve_rows"][a]), int(reg["arm_rows"][b])],
                              "sleeve_vertices": list(map(int, p)), "arm_vertices": list(map(int, q)),
                              "strict_interior_witnesses": cuts})
    return crossings, len(pairs)


def cell_extrema(points):
    stored = points.astype(np.float32)
    assert np.array_equal(points, stored)
    low = (stored.astype(np.float64) + np.nextafter(stored, np.float32(-np.inf)).astype(np.float64)) / 2.
    high = (stored.astype(np.float64) + np.nextafter(stored, np.float32(np.inf)).astype(np.float64)) / 2.
    grid = max(float(m).as_integer_ratio()[1] for m in np.concatenate((low, high)).flat)
    options = [[tuple(int(value*grid) for value in point)
               for point in product(*zip(a, b, strict=True))]
               for a, b in zip(low, high, strict=True)]
    # The affine orientation is multi-affine in all twelve coordinates.
    # Its exact extrema over the rounding cell therefore occur on these 4096 corners.
    extrema = [(determinant(*p), p) for p in product(*options)]
    return min(extrema), max(extrema), grid


def orientation_interval(points, ids, memo):
    key = tuple(ids)
    if key in memo:
        return memo[key]
    lo, hi, scale = cell_extrema(points[list(ids)])
    interval = [str(Fraction(lo[0], scale**3)), str(Fraction(hi[0], scale**3))]
    result = {"point_indices": list(ids), "interval": interval,
              "strict_sign_certified": (1 if lo[0] > 0 else -1 if hi[0] < 0 else 0)}
    memo[key] = result
    return result


def certify_crossing(points, crossing, memo):
    for witness in crossing["strict_interior_witnesses"]:
        p, q = witness["edge_ids"]
        a, b, c = witness["face_ids"]
        quantities = [(a, b, c, p), (a, b, c, q), (p,q,a,b), (p,q,b,c), (p,q,c,a)]
        proofs = [orientation_interval(points, ids, memo) for ids in quantities]
        signs = [x["strict_sign_certified"] for x in proofs]
        if signs[0] * signs[1] < 0 and signs[2] and signs[2] == signs[3] == signs[4]:
            return {"full_finite_edge_certified_under_rounding": True, "interval_proofs": proofs, **witness}
    return {"full_finite_edge_certified_under_rounding": False}


def potentials(local, matrix, registered, crosses):
    first = crosses[0]["sleeve_vertices"]
    common = set(first)
    for cross in crosses:
        common.intersection_update(cross["sleeve_vertices"])
    out = []
    for pivot in sorted(common):
        for arm in {tuple(w["arm_vertices"]) for w in crosses}:
            identity = [*arm, pivot]
            raw = local[identity]
            lo, hi, grid = cell_extrema(raw)
            if not lo[0] < 0 < hi[0]:
                continue
            counter = []
            for scalar, coords in (lo, hi):
                potential = raw + .99 * (np.asarray(coords, np.float64) / grid - raw)
                assert potential.astype(np.float32).tobytes() == raw.astype(np.float32).tobytes()
                variant = local.copy()
                variant[identity] = potential
                intersection, _ = exhaustive_finite(variant, registered)
                gap = check_parts(variant @ matrix[:3, :3].T + matrix[:3, 3], registered)["gap_mm"]
                counter.append({"exact_determinant_at_the_closed_cell_limit": str(Fraction(scalar, grid**3)),
                                "exact_determinant_at_potential": str(determinant(*exact_points(potential))),
                                "new_local_points": potential.tolist(), "still_same_float32_bytes": True,
                                "actual_finite_pairs": [row["triangle_rows"] for row in intersection],
                                "independent_numeric_min_gap_mm": gap})
            out.append({"finite_reference_vertices": identity, "certified_extrema_corners": 4096,
                        "common_encoded_local_bytes": raw.astype("<f4").tobytes().hex(),
                        "contrasting_inside_cell_versions": counter,
                        "genuine_opposite_registered_geometric_outcome":
                            bool(counter[0]["actual_finite_pairs"]) != bool(counter[1]["actual_finite_pairs"])})
    return out


def at(scene, actor, f):
    graph = set_frame(scene, f)
    assert float(scene.frame_current_final) == f
    actor = actor.evaluated_get(graph)
    local, matrix = arrays(actor)
    return local.astype(np.float64), matrix


def bits(value):
    return int(np.float32(value).view(np.uint32))


def scene_frame(code):
    return float(np.uint32(code).view(np.float32))


def freeze(orig_public, translated, output):
    began = time.perf_counter()
    authority = json.loads(orig_public.read_bytes())["cases"]["midpose"]
    shifted = json.loads(translated.read_bytes())["cases"]["shifted"]
    assert pin(ORACLE097)["sha256"] == ORACLE097_SHA
    old = json.loads(ORACLE097.read_bytes())
    height = float(shifted["initial_frame"] - authority["initial_frame"])
    assert height and 2.**int(math.log2(authority["initial_frame"])) <= shifted["initial_frame"] < 2.**(int(math.log2(authority["initial_frame"]))+1)
    assert pin(Path(authority["blend"]["path"])) == authority["blend"]
    assert pin(Path(shifted["blend"]["path"])) == shifted["blend"]
    with np.load(authority["registration"]["path"], allow_pickle=False) as npz:
        reg = {key: npz[key] for key in npz.files}
    scene, actor, _, _ = open_asset(Path(authority["blend"]["path"]), authority, reg)
    frozen, rounding_cases = {}, {}

    def sample(f):
        if f not in frozen:
            local, matrix = at(scene, actor, f)
            definite, candidates = exhaustive_finite(local, reg)
            frozen[f] = {"frame": f, "offset_time_s": (f - authority["initial_frame"]) / authority["fps"],
                         "local_sha256": digest_array(local), "world_sha256": digest_array(local @ matrix[:3, :3].T + matrix[:3, 3]),
                         "exact_encoded_pair_count": len(definite), "exact_rows": [x["triangle_rows"] for x in definite],
                         "aabb_pairs_read": candidates}
        return frozen[f]

    windows = {}
    for label, low, high in (("entry", 49., 49.5), ("exit", 49.5, 50.)):
        l, u = bits(low), bits(high)
        starts = bool(sample(scene_frame(l))["exact_encoded_pair_count"])
        assert starts != bool(sample(scene_frame(u))["exact_encoded_pair_count"])
        while u - l > 1:
            mid = (l + u) // 2
            hit = bool(sample(scene_frame(mid))["exact_encoded_pair_count"])
            if starts == hit:
                l = mid
            else:
                u = mid
        after = [scene_frame(i) for i in range(l - 32, u + 33)]
        windows[label] = {"bit_adjacent_pair": [scene_frame(l), scene_frame(u)],
                          "station_frames": after, "adjacent_time_s": (scene_frame(u)-scene_frame(l))/authority["fps"]}
        for t in after:
            sample(t)
        for frame in [scene_frame(i) for i in range(l - 4, u + 5)]:
            local, matrix = at(scene, actor, frame)
            crosses, _ = exhaustive_finite(local, reg)
            if not crosses:
                continue
            visited = {}
            b = [certify_crossing(local, pair, visited) for pair in crosses]
            if not all(x["full_finite_edge_certified_under_rounding"] for x in b):
                counter = potentials(local, matrix, reg, crosses)
                rounding_cases[frame] = {"window": label, "frame": frame, "finite_proofs": b,
                                         "exact_pairs_as_encoded": len(crosses),
                                         "same_binary32_hypothetical_positions": counter}
    assert any(any(x["genuine_opposite_registered_geometric_outcome"]
                   for x in r["same_binary32_hypothetical_positions"]) and r["window"] == "entry"
               for r in rounding_cases.values())
    assert any(any(x["genuine_opposite_registered_geometric_outcome"]
                   for x in r["same_binary32_hypothetical_positions"]) and r["window"] == "exit"
               for r in rounding_cases.values())
    scene, actor, _, _ = open_asset(Path(shifted["blend"]["path"]), shifted, reg)
    for t, row in frozen.items():
        local, matrix = at(scene, actor, t + height)
        assert digest_array(local) == row["local_sha256"] and digest_array(local @ matrix[:3, :3].T + matrix[:3, 3]) == row["world_sha256"]
    inherited = sorted({frame for k,v in old.items() if k in ("old_ordinary_actual_frames", "dense_frames",
                        "interleaved_half_steps", "additional_interleaved_reserve", "outside_frames", "near_frames") for frame in v})
    independent = [49. + (19 + i*218)/32768. for i in range(145)]
    assert not set(independent)&set(inherited)
    inputs = sorted(set(inherited) | set(independent) | {x for w in windows.values() for x in w["station_frames"]})
    sequences = {"native_boundary_windows": windows, "source_independent_frames": inputs,
                 "new_irregular_holdout_frames": independent,
                 "shifted_case_all_frames": [x+height for x in inputs],
                 "source_core_256": old["dense_frames"],
                 "source_core_512": sorted(old["dense_frames"] + old["interleaved_half_steps"]),
                 "exterior": old["outside_frames"], "registered_near": old["near_frames"]}
    output.mkdir()
    save(output / "FREEZE.json", {"original": authority["blend"], "shifted": shifted["blend"],
                                 "base_097_station_manifest": pin(ORACLE097), "sequences": sequences,
                                 "offset": height, "fps": authority["fps"], "point_encoding": "Blender evaluated local float32",
                                 "start_before_candidate_ns": time.time_ns()})
    save(output / "ROUNDING_AND_FINITE.json", {"freeze": pin(output / "FREEZE.json"),
         "source_oracle_finite_rows": [x for _, x in sorted(frozen.items())], "same_encoded_cell_controls": list(rounding_cases.values()),
         "same_native_points_on_shifted_source_at_boundary": len(frozen),
         "blender_pid": os.getpid(), "elapsed_s": time.perf_counter() - began})


if __name__ == "__main__":
    freeze(*[Path(x).resolve() for x in sys.argv[sys.argv.index("--") + 1:]])
