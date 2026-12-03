"""Read-only independent review of the saved mesh, its fixed support and the ordinary tool reply."""
import hashlib
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_yanyite_patch_060_review"))
from review060 import digest, inventory, read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061")
PRIVATE = ROOT.with_name(ROOT.name + "-PRIVATE-SCORE")
HEALTHY = ROOT.with_name("M6-PLUGIN-REFINE-YANYITE-PATCH-060-PRIVATE-SCORE") / "diagnostic_001/reference_initial/NATIVE.npz"
RESEARCH = ROOT / "research"


def native(directory):
    with np.load(directory / "NATIVE.npz") as data:
        return dict(data)


def equal(left, right):
    assert set(left) == set(right)
    for field in left:
        a, b = left[field], right[field]
        assert a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes(), field


def parents(original, derived, lineage):
    # Unsplit polygons can have two native triangles. Identify each by its actual corners.
    native_rows = {(int(p), tuple(sorted(v))): i
                   for i, (p, v) in enumerate(zip(original["polygons"], original["triangles"]))}
    ids = []
    for p, v in zip(derived["polygons"], derived["triangles"]):
        parent = int(lineage["parent_triangle"][p])
        if parent < 0:
            parent = native_rows[int(lineage["parent_polygon"][p]), tuple(sorted(v))]
        ids.append(parent)
    return np.array(ids)


def interpolate(world, source_triangles, lineage):
    corners = world[source_triangles[lineage["new_vertex_parent_triangle"]]]
    new_points = np.einsum("ij,ijk->ik", lineage["new_vertex_parent_barycentric"], corners)
    np.testing.assert_array_equal(lineage["new_vertex"], np.arange(len(world), len(world) + len(corners)))
    return np.vstack((world, new_points)) * 1000


def area(triangles):
    return np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0],
                                   triangles[:, 2] - triangles[:, 0]), axis=1) / 2


def rms(errors, areas):
    # Integral of squared norm of a linear vector field on each reference triangle.
    mean_sq = (np.sum(errors**2, axis=(1, 2)) + np.sum(errors.sum(axis=1)**2, axis=1)) / 12
    return math.sqrt(np.average(mean_sq, weights=areas))


def guide_and_angles(plan, original, zero, active, lineage):
    tris = zero["triangles"]
    dist = np.linalg.norm(active["world"] - zero["world"], axis=1)
    changed = (dist[tris] > 0).any(axis=1)
    origin_ids = parents(original, zero, lineage)
    ring_lower = {}
    for s in plan["subdivisions"]:
        face = s["source_triangle"]
        ids = lineage["new_vertex"][lineage["new_vertex_parent_triangle"] == face]
        limits = [list(map(Fraction, pt["barycentric_exact"])) for pt in s["interior"]]
        np.testing.assert_allclose(np.array(limits, dtype=float),
                                   lineage["new_vertex_parent_barycentric"][lineage["new_vertex_parent_triangle"] == face],
                                   atol=2e-15, rtol=0)
        assert list(dist[ids] > 0) == [False, False, False, True]
        # The three fixed ring vertices form an exact scaled copy of the parent triangle.
        r = Fraction(plan["ring_fraction"])
        low = [(1 - r) * coordinate for coordinate in limits[3]]
        assert all(limits[i] == [low[k] + r * int(i == k) for k in range(3)] for i in range(3))
        inner = tris[(origin_ids == face) & changed]
        assert len(inner) == 3 and np.isin(inner, ids).all()
        ring_lower[face] = low
    pieces = plan["guide_pieces"]
    for group in sorted({row["segment"] for row in pieces}):
        intervals = sorted(tuple(map(Fraction, row["parameter"])) for row in pieces if row["segment"] == group)
        assert intervals[0][0] == 0 and intervals[-1][1] == 1
        assert all(a[1] == b[0] for a, b in zip(intervals, intervals[1:]))
    for row in pieces:
        face = row["native_triangle"]
        if face not in ring_lower:
            continue
        start, end = (list(map(Fraction, row[key])) for key in ("start_barycentric", "end_barycentric"))
        lo, hi = Fraction(0), Fraction(1)
        for a, b, floor in zip(start, end, ring_lower[face]):
            if a == b and a <= floor:
                hi = lo
                break
            if b > a:
                lo = max(lo, (floor - a) / (b - a))
            if b < a:
                hi = min(hi, (floor - a) / (b - a))
        assert hi <= lo, "a nonzero part of the frozen guide entered the moving interior"
    adjacent = {}
    for row, (a, b, c) in enumerate(tris):
        for edge in ((a, b), (b, c), (c, a)):
            adjacent.setdefault(tuple(sorted(edge)), []).append(row)
    pairs = np.array([pair for pair in adjacent.values() if len(pair) == 2 and changed[pair].any()])
    def angles(state):
        w = state["world"][tris]
        normals = np.cross(w[:, 1] - w[:, 0], w[:, 2] - w[:, 0])[pairs]
        numer = np.linalg.norm(np.cross(normals[:, 0], normals[:, 1]), axis=1)
        denom = np.einsum("ij,ij->i", normals[:, 0], normals[:, 1])
        return np.degrees(np.arctan2(numer, denom))
    differences = np.abs(angles(active) - angles(zero))
    return {"guide_pieces_fixed": len(pieces), "native_guide_faces": len({s["native_triangle"] for s in pieces}),
            "changed_child_faces": int(changed.sum()), "max_adjacent_angle_change_deg": float(differences.max()),
            "max_angle_face_pair": pairs[np.argmax(differences)].tolist()}


def score(plan, original, zero, active, lineage, private):
    assert digest(HEALTHY) == "d45c2c35ecd91d5d2d24f749e1cb207b393bd2a98d8b68dc62612f222b72a383"
    with np.load(HEALTHY) as f:
        healthy, healthy_faces = f["world"], f["triangles"]
    tris = zero["triangles"]
    source = original["triangles"]
    parent = parents(original, zero, lineage)
    domain = plan["score_domain"]
    inspected = domain["inspection"]
    np.testing.assert_array_equal(np.sort(source[inspected], axis=1), np.sort(healthy_faces[inspected], axis=1))
    ref = interpolate(healthy, source, lineage)
    base = interpolate(original["world"], source, lineage)
    zero_mm, active_mm = zero["world"] * 1000, active["world"] * 1000
    zero_error = float(np.max(np.linalg.norm(zero_mm - base, axis=1)))
    before, after = base - ref, active_mm - ref
    moved = np.any(zero_mm != active_mm, axis=1)
    areas = area(ref[tris])
    out = {"max_zero_to_original_surface_mm": zero_error}
    assert zero_error < 0.000025
    for key, tag in (("primary_known_rows", "primary_excluding_input_parent_faces"),
                     ("strict_known_rows", "strict_historical_common_corner")):
        mask = np.isin(parent, domain[key])
        t, a = tris[mask], areas[mask]
        b, d = before[t], after[t]
        start, end = rms(b, a), rms(d, a)
        # The x component alone exceeds tolerance everywhere, including triangle interiors.
        assert all(np.max(x[:, :, 0]) < -domain["tolerance_mm"] for x in (b, d))
        source_stats = private["private_disjoint_and_strict_scoring"][tag]["assessment"]
        assert abs(start - source_stats["before"]["known_joint_domain"]["rms_mm"]) < 1e-8
        assert abs(end - source_stats["current"]["known_joint_domain"]["rms_mm"]) < 1e-8
        footprint = moved[t].any(axis=1)
        changed_parents = np.unique(parent[mask][footprint]).tolist()
        out[key] = {"source_faces": len(domain[key]), "area_mm2": float(a.sum()),
                    "rms_original_mm": start, "rms_active_mm": end, "gain_mm": start - end,
                    "area_over_tolerance_before_and_after_mm2": float(a.sum()),
                    "support_area_mm2": float(a[footprint].sum()), "changed_parents": changed_parents}
        if key == "primary_known_rows":
            # This fixed basis has a single movable corner in each of three affected child faces.
            # Give it the whole four-node displacement budget in any direction, ignoring slope
            # and the three mark goals. Its barycentric weight averages 1/3 on each triangle.
            assert changed_parents == [38032] and footprint.sum() == 3
            assert (moved[t[footprint]].sum(axis=1) == 1).all()
            assert len(np.unique(t[footprint][moved[t[footprint]]])) == 1
            cap = plan["dose"]["original_total_mm"]
            max_err = float(np.linalg.norm(b[footprint], axis=2).max())
            reduction_sq = 2 * max_err * cap * a[footprint].sum() / (3 * a.sum())
            # A zero-amplitude derived vertex can be off the exact parent by at most zero_error.
            optimistic_gain = start - math.sqrt(max(0., start**2 - reduction_sq)) + zero_error
            assert optimistic_gain < domain["separate_paired_sensitivity_mm"]
            out["frozen_basis_optimistic_unmarked_gain_bound"] = {
                "total_budget_given_to_one_control_mm": cap, "max_native_error_on_its_support_mm": max_err,
                "upper_rms_gain_mm_including_zero_discrepancy": optimistic_gain,
                "paired_threshold_mm": domain["separate_paired_sensitivity_mm"]}
    out["unknown_reference_area_mm2"] = float(area(healthy[source[domain["unknown_kept"]]] * 1000).sum())
    return out


def image_evidence():
    views = {}
    for view in ("front", "target_angle", "portrait"):
        def rgb(folder):
            with Image.open(RESEARCH / folder / (view + ".png")) as image:
                return np.asarray(image.convert("RGB"), dtype=np.int16)
        original = rgb("zero_001/states/original")
        np.testing.assert_array_equal(original, rgb("original_repeat_001"))
        zero = rgb("zero_001/states/zero")
        views[view] = {}
        for name, delta in (("off_vs_original", zero - original),
                            ("on_vs_off", rgb("detail_001/states/detail") - zero)):
            peak = np.abs(delta).max(axis=2)
            views[view][name] = {"pixels_at_least_4_of_255": int((peak >= 4).sum()), "max_rgb": int(peak.max())}
    return views


def main():
    inventories = [inventory(ROOT, "53027ef30471819b2c060d09663aa85ebe7db301946e250948932255e8331d41"),
                   inventory(PRIVATE, "3ee1eae0c1a5e4f9f84d857305b78b4bae6b0b1aad70a2556cbd648e995f391f")]
    plan_path = ROOT / "planning/PUBLIC_PLAN_001.json"
    assert digest(plan_path) == "55b15ddc86a4e7be8309992b0e5f127990c83d57f3c62892f04216fe32a71b57"
    plan = read(plan_path)
    custody = read(RESEARCH / "detail_cold_001/EXACT_COLD_CUSTODY_001.json")
    blend_hash = digest(RESEARCH / "detail_001/detail.blend")
    assert blend_hash == custody["same_exact_file"]["sha256"]
    assert custody["actual_hot_pid"] != custody["actual_cold_pid"] and custody["real_toggle_sequence"] == [1, 0, 1]
    original = native(RESEARCH / "zero_001/states/original")
    cold = RESEARCH / "detail_cold_001"
    zero, active = (native(cold / "states" / name) for name in ("disabled", "enabled"))
    equal(active, native(RESEARCH / "detail_001/states/detail"))
    equal(zero, native(RESEARCH / "detail_001/states/zero"))
    equal(active, native(cold / "states/enabled_again"))
    with np.load(cold / "ARCHIVED_MESH.npz") as archive:
        equal({k: original[k] for k in archive}, dict(archive))
    with np.load(RESEARCH / "zero_001/LINEAGE.npz") as source:
        lineage = dict(source)
    n = len(original["world"])
    np.testing.assert_array_equal(original["world"], active["world"][:n])
    delta = (active["world"] - zero["world"]) * 1000
    distance = np.linalg.norm(delta, axis=1)
    nodes = np.flatnonzero(distance)
    lifts = dict(zip(lineage["new_vertex_parent_triangle"][nodes - n].astype(str), distance[nodes].tolist()))
    np.testing.assert_allclose(distance[nodes], delta[nodes] @ plan["outward_world"], atol=1e-12)
    assert set(lifts) == {"37849", "38032", "38033", "38044"} and distance.sum() < plan["dose"]["original_total_mm"]
    lower = sum(m["target_mm_interval"][0] for m in plan["dose"]["marks"])
    assert lower > plan["dose"]["original_total_mm"]
    private = read(PRIVATE / "baseline/ACTUAL_SCORE_001.json")
    results = score(plan, original, zero, active, lineage, private)
    refusal = read(ROOT / "audit/ACTUAL_ORDINARY_REFUSAL_001.json")
    frames = []
    for name in ("actual_app_request", "actual_app_reply"):
        frame = refusal[name]
        with Path(frame["path"]).open("rb") as f:
            f.seek(frame["offset"])
            data = f.read(frame["bytes"])
        assert hashlib.sha256(data).hexdigest() == frame["sha256"]
        frames.append(json.loads(data))
    tx, rx = frames
    assert tx["params"]["arguments"]["op"] == "bind" and tx["id"] == rx["id"]
    assert rx["result"]["isError"] and "local_refine_approved_source_face_mismatch" in rx["result"]["content"][0]["text"]
    output = {"delivery": "f2d3b1d1f8df04da42fe5c871ec255c76ac7f092", "inventories": inventories,
              "tested_product": "1e0ecce5604be8af1b61c3426a8c66f1be8a370a", "blend_sha256": blend_hash,
              "distinct_pids": [custody["actual_hot_pid"], custody["actual_cold_pid"]], "cold_toggles": [1, 0, 1],
              "original_controls_fixed": n, "new_controls": len(delta) - n, "active_controls": len(nodes),
              "active_displacements_by_parent_mm": lifts, "sum_mm": float(distance.sum()), "three_mark_lower_mm": lower,
              "geometry": guide_and_angles(plan, original, zero, active, lineage), "ordinary_bind_result": refusal["literal_normal_error"],
              "unmarked_area": results, "actual_pixels": image_evidence()}
    (HERE / "RESULTS.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
