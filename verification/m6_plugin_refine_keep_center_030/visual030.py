"""Freeze and independently check native optical samples for the added 030 periphery."""
from __future__ import annotations

import argparse
from pathlib import Path
import struct

import numpy as np
from PIL import Image

from run030 import CASES, ROOT, checked, pin, put, read
from score030 import normal_weights, packet, relax


FREEZE = ROOT / "visual_preregister_002"
SPANS_MM = (72.0, 64.0, 48.0, 36.0, 24.0, 16.0, 12.0, 8.0, 4.0)
MIN_READABLE_PX = 2.0
REGISTRATION_MARGIN_PX = 0.08


def unit(v):
    return v / np.linalg.norm(v)


def basis(pose):
    back = unit(np.asarray(pose["back"]))
    right = unit(np.cross(pose.get("up", [0, 0, 1]), back))
    return np.stack((right, np.cross(back, right), back), axis=1)


def predicted_pixels(points, pose, size):
    camera = (np.asarray(points) - pose["target"]) @ basis(pose)
    return size / 2 + camera[..., :2] * [1, -1] * size / np.float32(pose["scale"])


def actual_pixels(points, receipt):
    pose = np.asarray(receipt["world_camera"])
    camera = (np.asarray(points) - pose[:3, 3]) @ np.linalg.inv(pose[:3, :3]).T
    size = np.asarray(receipt["full_resolution"])
    return size / 2 + camera[..., :2] * [1, -1] * size / np.float32(receipt["scale"])


def in_bounds(points, crop):
    xy = np.asarray(points)
    bounds = np.asarray(crop)
    return ((xy >= bounds[:2]) & (xy < bounds[2:])).all(axis=-1)


def open_face_estimate(world, faces, tri_id, bary, cameras, outward):
    """Independent subject-only geometric prediction. Blender scene rays supersede it."""
    tri = world[faces]
    normal = np.cross(tri[tri_id, 1] - tri[tri_id, 0], tri[tri_id, 2] - tri[tri_id, 0])
    normal = unit(normal)
    back = cameras[:, 2]
    if normal @ outward < .25 or normal @ back <= .025:
        return False
    camera_tri = tri @ cameras
    query = bary @ camera_tri[tri_id]
    box = ((camera_tri[..., :2].min(axis=1) <= query[:2]) &
           (camera_tri[..., :2].max(axis=1) >= query[:2])).all(axis=1)
    candidates = np.flatnonzero(box)
    shifted = camera_tri[candidates] - query
    delta = shifted[:, 1:, :2] - shifted[:, :1, :2]
    origin = -shifted[:, 0, :2]
    den = delta[:, 0, 0] * delta[:, 1, 1] - delta[:, 0, 1] * delta[:, 1, 0]
    ok = den != 0
    da = np.divide(origin[:, 0] * delta[:, 1, 1] - origin[:, 1] * delta[:, 1, 0], den,
                   out=np.full_like(den, -np.inf), where=ok)
    db = np.divide(delta[:, 0, 0] * origin[:, 1] - delta[:, 0, 1] * origin[:, 0], den,
                   out=np.full_like(den, -np.inf), where=ok)
    indices = np.flatnonzero(ok & (da >= -1e-12) & (db >= -1e-12) & (da+db <= 1+1e-12))
    if not len(indices):
        return False
    corners = shifted[indices, :, 2]
    heights = corners[:, 0] + da[indices] * (corners[:, 1] - corners[:, 0]) + db[indices] * (corners[:, 2] - corners[:, 0])
    highest = candidates[indices[np.abs(heights - heights.max()) < 1e-8]]
    return highest.tolist() == [tri_id]


def digital_forecast(name, row, baseline):
    registration = read(checked(row["registration"]))
    measured = read(checked(baseline["baseline_stage"]))["original_measure"]
    original = packet(row["old_original_native"]["arrays"])
    selected = packet(baseline["native"]["arrays"])
    faces = original["triangles"]
    world = original["world"]
    matrix = original["matrix"]
    outward = unit(np.asarray(registration["view_direction_outward"]))
    mm = registration["units_m"] * 1000
    edges, lengths, corners, transition, fixed, boundary, support = normal_weights(registration, world, faces, mm)
    for key in ("triangles", "loops", "polygons", "matrix"):
        np.testing.assert_array_equal(selected[key], original[key])
    axial = np.zeros(len(world))
    approved = np.zeros(len(world), bool)
    for sample in measured["points"]:
        if sample["zone"] == "permitted_write_region" and sample["classification"] != "unmatched":
            approved[sample["vertex"]] = True
            axial[sample["vertex"]] = sample["signed_target_mm"]
    eligible = approved & transition & ~fixed & ~boundary
    reachable = np.full(len(world), np.inf)
    reachable[corners[eligible[corners]]] = 0
    local = edges[eligible[edges].all(axis=1)]
    eligible &= np.isfinite(relax(reachable, local, np.ones(len(local))))
    old = ((selected["world"] - world) @ outward) * mm
    # A forecast from the frozen original readings, with actual ordinary medium
    # coordinates pinned throughout the old brush. It does not supply repair targets.
    seeds = np.where(eligible & (axial > .105), np.minimum(axial - .005, 1.018), 0.)
    seeds[support] = old[support]
    live = (seeds > 0)[edges].any(axis=1)
    field = relax(seeds, edges[live], np.maximum(0., .55 * lengths[live] - .004))
    local = original["local"].astype(float) + (field[:, None] * outward / mm) @ np.linalg.inv(matrix[:3, :3]).T
    native = local.astype(np.float32)
    native[support] = selected["local"][support]
    forecast = native @ matrix[:3, :3].T + matrix[:3, 3]
    moved = np.linalg.norm(forecast - selected["world"], axis=1) * mm > .003
    if not moved.any() or (moved & (support | fixed | boundary | ~eligible)).any():
        raise ValueError(f"{name}: forecast does not isolate peripheral motion")
    return selected, forecast, moved, support, outward, mm, registration


def freeze_case(name, row, baseline, where):
    old, after, moved, support, outward, mm, registration = digital_forecast(name, row, baseline)
    world, faces = old["world"], old["triangles"]
    config = read(checked(row["visual"]))
    angle = config["views"]["target_angle"]
    size = config["size"]
    tri_ids = np.flatnonzero(moved[faces].any(axis=1) & ~support[faces].all(axis=1))
    bary = np.full(3, 1/3)
    a = world[faces[tri_ids]].mean(axis=1)
    b = after[faces[tri_ids]].mean(axis=1)
    original_xy = predicted_pixels(a, angle, size)
    preview_xy = predicted_pixels(b, angle, size)
    amplitudes = np.linalg.norm(preview_xy - original_xy, axis=1)
    cameras = basis(angle)
    location = np.flatnonzero(in_bounds(original_xy, angle["crop"]) & in_bounds(preview_xy, angle["crop"]))
    ordered = sorted(location, key=lambda at: (-amplitudes[at], tri_ids[at]))
    at = next((i for i in ordered
              if open_face_estimate(world, faces, tri_ids[i], bary, cameras, outward)
              and open_face_estimate(after, faces, tri_ids[i], bary, cameras, outward)), None)
    if at is None:
        raise ValueError(f"{name}: no predicted first-hit peripheral source face")
    tri_id = tri_ids[at]
    if np.count_nonzero(old["polygons"] == old["polygons"][tri_id]) != 1:
        raise ValueError(f"{name}: selected ray cannot be uniquely bound to a native triangle")
    mark = {"triangle": int(tri_id), "polygon": int(old["polygons"][tri_id]), "vertices": faces[tri_id].tolist(),
            "corner_loops": old["loops"][tri_id].tolist(), "barycentric": bary.tolist()}
    config["regional_sampling"] = {"markers": [mark], "outward": outward.tolist()}
    config["first_view_set"] = "complete"
    scope = {"lower_lid": registration["hard_regions"]["lower_lid"],
             "cheek_transition": registration["transition_vertices"]}
    original_spans = {}
    for descriptor, ids in scope.items():
        original_spans[descriptor] = int(in_bounds(predicted_pixels(world[ids], angle, size), angle["crop"]).sum())
    close_view = None
    optical_px = None
    if amplitudes[at] < MIN_READABLE_PX + REGISTRATION_MARGIN_PX:
        for span_mm in SPANS_MM:
            if not .001 <= span_mm/mm < angle["scale"]:
                continue
            pose = {**angle, "target": a[at].tolist(), "scale": span_mm/mm, "crop": None}
            box = [0, 0, size, size]
            motion = float(np.linalg.norm(np.diff(predicted_pixels([a[at], b[at]], pose, size), axis=0)))
            nearby = {k: int(in_bounds(predicted_pixels(world[v], pose, size), box).sum()) for k, v in scope.items()}
            if motion >= MIN_READABLE_PX + REGISTRATION_MARGIN_PX and nearby["cheek_transition"] >= 8:
                close_view = {"scale_mm": span_mm, "forecast_motion_native_px": motion,
                              "projected_landmark_counts_not_ray_proof": nearby}
                optical_px = predicted_pixels([a[at], b[at]], pose, size).tolist()
                config["closeup"] = {"center_triangle": int(tri_id), "target": pose["target"],
                                     "scale": pose["scale"], **config["regional_sampling"]}
                break
    path = where / (name.upper()+"_VISUAL.json")
    put(path, config)
    return {"visual": pin(path), "baseline_native": baseline["native"]["arrays"],
            "baseline_geometry": baseline["preview"]["evaluated_geometry_sha256"],
            "baseline_reopen": baseline["reopen"], "archived_visual": row["visual"],
            "registration": row["registration"], "mark": mark,
            "moved_vertices_in_mark_forecast": [int(i) for i in faces[tri_id] if moved[i]],
            "forecast_selected_world": a[at].tolist(), "forecast_regional_world": b[at].tolist(),
            "original_view": {"forecast_motion_native_px": float(amplitudes[at]),
                  "full_xy": [original_xy[at].tolist(), preview_xy[at].tolist()],
                  "projected_landmark_counts_not_ray_proof": original_spans},
            "closeup": close_view, "optical_forecast_xy": optical_px,
            "sufficient_predicted_sampling": bool(amplitudes[at] >= MIN_READABLE_PX or close_view is not None)}


def freeze(where):
    accepted_path = ROOT / "intake/ACCEPTED_BASELINES.json"
    baselines = read(accepted_path)
    where.mkdir(parents=True, exist_ok=False)
    report = {name: freeze_case(name, read(ROOT/"intake"/(name+".json")), baselines[name], where) for name in CASES}
    put(where/"FROZEN.json", {"schema": "human-eye-030-periphery-visual-registration-v1",
         "accepted_baselines": pin(accepted_path), "phase": "before live regional preview",
         "selection": "Choose the sampled native open-triangle centroid with largest projected predicted new peripheral motion in the fixed oblique crop. Subject-only ray estimate screens candidates. Real scene rays control qualification.",
         "optical": "Use native independently rendered 1440px original registered oblique direction and studio. If the original angle predicts less than 2.08 px, use the widest of the frozen spans that predicts 2.08 px and includes eight original cheek transition points by projection.",
         "spans_mm": list(SPANS_MM),
         "previous_optical_setup": pin(ROOT/"visual_preregister_001/FROZEN.json"),
         "optical_setup_adjustment": "The initial static span sequence capped at 24 mm and excluded the necessary cheek context for the coarse Richie mesh. Add larger spans before any live candidate result. The native face, lights, look and axes are unchanged.",
         "cases": report})


def paired_images(payload):
    out = payload["images"]
    return out if isinstance(out, dict) else {row["role"]: row for row in out}


def assert_unchanged_view(cam1, cam2):
    assert cam1 == cam2, "The before and preview image frames differ"


def image_facts(meta, fallback):
    origin = meta.get("file", {}).get("path") or meta.get("path")
    path = Path(origin) if origin else fallback
    proof = pin(path)
    image = path.read_bytes()
    assert image[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", image[16:24]) == (meta["width"], meta["height"])
    assert proof["sha256"] == meta["sha256"] and proof["bytes"] == meta["bytes"]
    return proof


def pixel_comparison(before, preview, sample):
    """Count raw pixel differences at the actual sample and in the complete native image."""
    with Image.open(before["path"]) as original:
        a = np.asarray(original.convert("RGBA"))
    with Image.open(preview["path"]) as current:
        b = np.asarray(current.convert("RGBA"))
    assert a.shape == b.shape
    changed = np.any(a != b, axis=2)
    width, height = a.shape[1], a.shape[0]
    x, y = (int(v) for v in sample)
    x0, y0, x1, y1 = max(0, x-24), max(0, y-24), min(width, x+25), min(height, y+25)
    return {"pixels_changed": int(changed.sum()), "native_pixels": height * width,
            "near_sample_xyxy": [x0, y0, x1, y1],
            "pixels_changed_near_sample": int(changed[y0:y1, x0:x1].sum())}


def audit_series(name, complete, close, regional, directory, frozen):
    """Audit real native stage PNGs, source faces, camera and independently reopened vertices."""
    selected = packet(frozen["baseline_native"])
    body = complete.get("body", complete)
    assert body["status"] == "preview_view" and body["view_set"] == "complete"
    assert body["base_geometry_sha256"] == frozen["baseline_geometry"]
    expected = frozen["mark"]
    if regional is not None:
        with np.load(regional, allow_pickle=False) as raw:
            new = dict(raw)
        for key in ("triangles", "loops", "polygons", "matrix"):
            np.testing.assert_array_equal(new[key], selected[key])
    else:
        new = None
    actual = {}
    bound = selected["triangles"][expected["triangle"]]
    source_polygon_count = int(np.count_nonzero(selected["polygons"] == expected["polygon"]))
    assert source_polygon_count == 1
    moved = (np.asarray(selected["local"][bound]).view(np.uint32) !=
             np.asarray(new["local"][bound]).view(np.uint32)).any(axis=1) if new is not None else None
    if moved is not None:
        assert moved.any()
    registered = read(checked(frozen["visual"]))
    for bundle in (complete, close):
        if bundle is None:
            continue
        contents = bundle.get("body", bundle)
        for key in ("preview_ref", "base_geometry_sha256", "evaluated_geometry_sha256", "render_appearance_sha256",
                    "base_render_state_sha256", "preview_render_state_sha256", "camera_registration_sha256"):
            assert contents[key] == body[key], key
        images = paired_images(bundle)
        role = "target_angle" if bundle is complete else "closeup"
        row = images[role+"_before"]
        camera = row["camera"]
        assert_unchanged_view(camera, images[role+"_preview"]["camera"])
        size = registered["size"]
        assert camera["full_resolution"] == [size, size]
        if bundle is complete:
            assert camera["crop"] == registered["views"]["target_angle"]["crop"]
            original_pose = registered["views"]["target_angle"]
            assert camera["scale"] == original_pose["scale"]
            matrix = np.asarray(camera["world_camera"])
            pose_basis = basis(original_pose)
            np.testing.assert_allclose(matrix[:3,:3], pose_basis, atol=5e-7, rtol=0)
            np.testing.assert_allclose(matrix[:3,3], original_pose["target"] + 3*pose_basis[:,2], atol=5e-7, rtol=0)
            assert_unchanged_view(images["portrait_before"]["camera"], images["portrait_preview"]["camera"])
        else:
            original = paired_images(complete)["target_angle_before"]["camera"]
            np.testing.assert_array_equal(np.asarray(original["world_camera"])[:3,:3],
                                          np.asarray(camera["world_camera"])[:3,:3])
            assert camera["crop"] is None and camera["scale"] == registered["closeup"]["scale"]
        expected_roles = {"front", "target_angle", "portrait"} if bundle is complete else {"closeup"}
        assert set(images) == {key+"_"+state for key in expected_roles for state in ("before","preview")}
        records = {}
        for image_role, row in images.items():
            state = image_role.rsplit("_", 1)[1]
            geometry_key = "base_geometry_sha256" if state == "before" else "evaluated_geometry_sha256"
            assert row["preview_ref"] == body["preview_ref"]
            assert row["evaluated_geometry_sha256"] == body[geometry_key]
            native_frame = row.get("native_full_render", row.get("source_image"))
            assert native_frame["width"] == native_frame["height"] == size
            records[image_role] = image_facts(row, directory/(image_role+".png"))
        sampling = contents["regional_sampling" if bundle is complete else "closeup_sampling"]
        start, = sampling["marks"]
        for state, arrays in (("before", selected), ("preview", new)):
            mark = start[state]
            assert {f: mark[f] for f in expected} == expected
            triangle = mark["triangle"]
            assert all(selected[k][triangle].tolist() == mark[f] for k, f in (
                       ("triangles", "vertices"), ("polygons", "polygon"), ("loops", "corner_loops")))
            actual_xy = actual_pixels(mark["point_world"], camera)
            np.testing.assert_allclose(actual_xy, mark["full_xy"], rtol=0, atol=1e-7)
            if arrays is not None:
                np.testing.assert_allclose(np.asarray(mark["barycentric"]) @ arrays["world"][mark["vertices"]],
                                           mark["point_world"], rtol=0, atol=1e-11)
            assert mark["native_source_ray"] == "same_open_triangle", (name, role, state, mark)
            crop = camera["crop"] or [0, 0, size, size]
            assert in_bounds(actual_xy, crop)
        motion = np.asarray(start["preview"]["full_xy"]) - start["before"]["full_xy"]
        np.testing.assert_allclose(motion, start["motion_px"], rtol=0, atol=1e-8)
        sample_crop = np.asarray(start["before"]["full_xy"]) - np.asarray((camera["crop"] or [0,0])[:2])
        pixel_diff = pixel_comparison(records[role+"_before"], records[role+"_preview"], sample_crop)
        actual[role] = {"sampling": sampling, "native_motion_px": float(np.linalg.norm(motion)),
                        "native_pixel_comparison": pixel_diff, "received_images": records,
                        "encoded_wire_payload_bytes": bundle.get("payload_bytes"), "work": contents["work"]}
    sampled = max(item["native_motion_px"] for item in actual.values())
    return {"family": name, "independent_geometry_readback": new is not None,
            "native_polygon_triangle_count": source_polygon_count,
            "native_marker_vertices_confirmed_moved": bound[moved].tolist() if moved is not None else None,
            "views": actual, "sampling_gate": "pass" if sampled >= MIN_READABLE_PX else "insufficient_native_sampling",
            "interpretation": "The ray and pixels localize a changed patch. Appearance and residual geometry are separate judgments."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_subparsers(dest="command", required=True)
    freeze_args = options.add_parser("freeze")
    freeze_args.add_argument("--output", type=Path, default=FREEZE)
    audit_args = options.add_parser("audit")
    audit_args.add_argument("name", choices=CASES)
    audit_args.add_argument("complete", type=Path)
    audit_args.add_argument("--close", type=Path)
    audit_args.add_argument("--frozen", type=Path, default=FREEZE/"FROZEN.json")
    audit_args.add_argument("--regional-native", type=Path)
    audit_args.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        freeze(args.output)
    else:
        result = audit_series(args.name, read(args.complete), read(args.close) if args.close else None,
                              args.regional_native, args.complete.parent, read(args.frozen)["cases"][args.name])
        put(args.output, result)
