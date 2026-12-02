"""Reconstruct the skin under the actual narrow foreground from 039's original and trial meshes."""
from fractions import Fraction as F
import json

import numpy as np


def weights(triangle, point):
    a, b, c = triangle
    def area(u, v, w):
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])
    denominator = area(a, b, c)
    if not denominator:
        return None
    return (area(b, c, point) / denominator, area(c, a, point) / denominator,
            area(a, b, point) / denominator)


def affine(corners, w):
    return tuple(sum(a * b for a, b in zip(w, col, strict=True)) for col in zip(*corners, strict=True))


def rational(row):
    return tuple(F(float(x)) for x in row)


def project(world_point, direction):
    x, y, z = world_point
    return y - x * direction[1] / direction[0], z - x * direction[2] / direction[0]


def nearest_skin(world, faces, sample):
    # The original Blender QA used a ray exactly along -X. Native Y/Z extrema are exact
    # for these binary floats. All tests for the retained rows use rational arithmetic.
    yz = world[faces, 1:]
    point = np.array([float(x) for x in sample])
    candidates = np.flatnonzero(((yz.min(axis=1) <= point) & (point <= yz.max(axis=1))).all(axis=1))
    hits = []
    for i in candidates:
        triangle = [rational(v) for v in world[faces[i]]]
        w = weights([v[1:] for v in triangle], sample)
        if w is not None and min(w) >= 0:
            hits.append((affine(triangle, w)[0], int(i), w))
    hits.sort(reverse=True)
    assert hits and min(hits[0][2]) > 0 and (len(hits) == 1 or hits[0][0] > hits[1][0])
    return hits[0]


def check_panel(root):
    path = root / "engineering/ordinary_004/B_midgap"
    def read(name):
        return json.loads((path / name).read_bytes())
    hits = read("FIRST_HITS.json")
    panel = [rational(v) for v in hits["foreground_mesh"]["world_vertices"]]
    assert len({v[0] for v in panel}) == 1
    panel_x = panel[0][0]
    blocked, = [r for r in hits["rays"] if r["visible_top"] != r["expected_skin"]]
    assert blocked["offset_mm"] == .87 and blocked["visible_top"] == hits["foreground_mesh"]["name"]
    sample = rational(blocked["hit_world"])[1:]
    cfg = read("LIVE_PROFILE_039.json")["local_refine"]["registration"]
    axis_ray = (F(-1), F(0), F(0))
    registered_ray = rational(cfg["visibility_ray"]["direction_world"])
    trial = read("SUBTLE_TRIAL.json")["body"]
    review = read("SUBTLE_LOCAL_REVIEW.json")["body"]
    revert = read("SUBTLE_REVERT.json")["body"]
    assert trial["preview_ref"] == review["preview_ref"] == revert["preview_ref"]
    assert trial["evaluated_geometry_sha256"] == review["evaluated_geometry_sha256"]
    assert review["checks"]["status"] == "pass" and "save_if_selected" in review["next_actions"]
    assert review["local_profile"]["sections"]["horizontal_radius_div_2"]["status"] == "unknown"
    assert revert["base_evaluated_geometry_exact"] and read("SUBTLE_REVERT_STATE.json")["response"] == read("NATIVE_BEFORE.json")["response"]
    assert not list((path / "delivery").glob("*.blend"))
    with np.load(path / "NATIVE_BEFORE.npz") as original, np.load(path / "NATIVE_SUBTLE.npz") as proposed:
        faces = original["triangles"]
        before, after = original["world"], proposed["world"]
        assert np.array_equal(faces, proposed["triangles"])
        moved = np.flatnonzero(np.any(before != after, axis=1))
        x0, face, w = nearest_skin(before, faces, sample)
        x1, face1, _ = nearest_skin(after, faces, sample)
        assert face == face1 and face != cfg["source_triangle"] and len(moved) == trial["affected_control_vertices"]
        vertices = faces[face]
        assert set(vertices) <= set(moved) <= set(cfg["transition_vertices"])
        assert not (set(moved) & set().union(*cfg["hard_regions"].values()))
        tri0 = [rational(v) for v in before[vertices]]
        tri1 = [rational(v) for v in after[vertices]]
        p0, p1 = affine(tri0, w), affine(tri1, w)
        assert p0 == (x0, *sample) and panel_x > max(x0, x1, p1[0])
        for direction in (axis_ray, registered_ray):
            screen = [project(v, direction) for v in panel]
            def under_panel(v):
                pt = project(v, direction)
                return any(min(weights([screen[i] for i in indices], pt)) >= 0
                           for indices in ((0, 1, 2), (0, 2, 3))) and v[0] < panel_x
            for tri, mesh in ((tri0, before), (tri1, after)):
                footprint = [project(v, direction) for v in tri]
                assert all(min(weights(footprint, corner)) > 0 for corner in screen)
                assert all(not under_panel(rational(mesh[i])) for i in moved)
            assert under_panel(p0) and under_panel(p1)
    return {"case":"039 B_midgap actual subtle trial and actual revert; no commit sent",
            "registered_face":cfg["source_triangle"], "hidden_native_face":face, "vertices":vertices.tolist(),
            "barycentric_before":[str(x) for x in w], "actual_model_mesh_vertices_moved":len(moved),
            "occluder_mm_yz":[float((max(v[k] for v in panel)-min(v[k] for v in panel))*1000) for k in (1,2)],
            "fixed_ray_outward_change_mm":float((x1-x0)*1000),
            "same_material_point_outward_change_mm":float((p1[0]-p0[0])*1000),
            "same_material_point_outward_change_mm_exact":str((p1[0]-p0[0])*1000),
            "same_point_behind_foreground_mm_before_after":[float((panel_x-p[0])*1000) for p in (p0,p1)],
            "all_four_foreground_corners_strictly_inside_projected_moving_face_at_both_ends":True,
            "moved_vertices_under_this_foreground_at_either_end":0,
            "tested_views":["actual -X fixture ray","registered visibility ray"],
            "ordinary_review":review["checks"]["status"],"whole_horizontal_profile":"unknown",
            "save_offered":True,"ordinary_commit_exercised":False,"exact_revert":True,"files":0}


def face_control(root):
    """Freeze a second-family test location from the existing ordinary Face draft, before any 040 run."""
    path = root / "runtime/formal_001/s03"
    reg = json.loads((path/"cold_geometry/JOB.json").read_bytes())["registration"]
    scene = json.loads((path/"cold_geometry/NATIVE_REOPEN.json").read_bytes())["scene_objects"]
    assert [o["name"] for o in scene if o["type"] == "MESH"] == [reg["object_name"]]
    assert reg["visibility_ray"]["direction_world"] == [0,0,-1]
    with np.load(path/"cold_before/NATIVE.npz") as b, np.load(path/"cold_geometry/NATIVE.npz") as a:
        faces = b["triangles"]
        # Source row 13391 is separate from the registered anchor. The ray routine uses
        # depth, horizontal, vertical axes in that order, so exchange Z and X.
        i = 13391
        assert faces[i].tolist() == [6882,6741,6740] and i != reg["source_triangle"]
        assert set(faces[i]) <= set(reg["transition_vertices"])
        assert not set(faces[i]) & set().union(*reg["hard_regions"].values())
        original, trial = (v["world"][:,[2,0,1]] for v in (b,a))
        centroid = affine([rational(pt) for pt in original[faces[i]]], (F(1,3),)*3)
        front = centroid[0] + F(4,1000)
        half_width, half_height = F(2,100000), F(35,1000000)
        corners = [(centroid[1]+u*half_width,centroid[2]+v*half_height)
                   for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))]
        for mesh in (original, trial):
            for sample in [*corners, centroid[1:]]:
                z, face, barycentric = nearest_skin(mesh,faces,sample)
                assert face == i and min(barycentric) > 0 and front > z
        change = affine([rational(pt) for pt in trial[faces[i]]], (F(1,3),)*3)[0] - centroid[0]
        assert change > F(12,100000)
        return {"type":"offline fixture design only; foreground not present in 039 Face",
                "asset_sha256":"a0d2c95d87b5187060df2b2d0a03acbddeebcb847b66087afa2b15e934ceeb6e",
                "frame":reg["frame"],"registration_face":reg["source_triangle"],"moving_face":i,"vertices":faces[i].tolist(),
                "material_center_weights":["1/3"]*3, "surface_center_world_m_xyz":[float(centroid[i]) for i in (1,2,0)],
                "plate_front_world_m_xyz":[[float(x),float(y),float(front)] for x,y in corners],
                "behind_control_delta_z_from_original_center_m":-.004,
                "original_039_same_point_motion_mm":float(change*1000),
                "four_corners_inside_same_moving_face_in_both_existing_meshes":True}
