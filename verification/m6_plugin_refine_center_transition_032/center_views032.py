"""Freeze native center-triangle optical witnesses using the two actual 031 restore points."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_plugin_refine_keep_center_030"))
sys.path.insert(0, str(HERE.parent/"m6_plugin_refine_last_stroke_review_031"))
import reopened_views031 as archive


RUN = archive.RUN.with_name("M6-PLUGIN-REFINE-CENTER-TRANSITION-032")
FREEZE = RUN/"visual_preregister_002"
CASES = ("face", "richie")
CONTRACT = "dc9aacea5:docs/M6_PLUGIN_REFINE_CENTER_TRANSITION_032_TASK.md"
need, pin, checked, read, write = archive.need, archive.pin, archive.checked, archive.read, archive.write


def freeze_case(name, out):
    from visual030 import basis, in_bounds, open_face_estimate, predicted_pixels

    def pixels(a, b, pose, size):
        xy = predicted_pixels([a, b], pose, size)
        return {"points_full_xy": xy.tolist(), "motion_native_px": float(np.linalg.norm(xy[1]-xy[0]))}

    intake_path = archive.RUN/"intake"/(name+".json")
    intake = read(intake_path)
    before_path = checked(intake["accepted_native"]["arrays"])
    pose_archive = archive.RUN/"runtime/formal_001"/name
    selected_path = pose_archive/"REGISTERED_SELECTED.json"
    end_path = pose_archive/"NATIVE_STATE_PROOF.json"
    restored = read(end_path)
    selected = read(selected_path)["selected"]["preview"]
    need(restored["unchanged"] and not restored["deliveries"] and restored["before"] == restored["after"]
         and all(selected[key] == value for key, value in intake["accepted_preview"].items()),
         "The 031 actual reverted start is not the pinned medium")
    public = read(checked(intake["source_public"]))
    reg = read(checked(public["registration"]))
    measure_path = checked(public["measurement"])
    reference_spec = read(measure_path)["reference"]
    reference = pin(reference_spec["path"])
    need(reference["sha256"] == reference_spec["sha256"], "Approved surface differs from the bound native measurement")
    config = read(checked(intake["regional_visual"]))
    source_id = reg["source_triangle"]
    with np.load(before_path, allow_pickle=False) as stored:
        local, world, transform = stored["local"], stored["world"], stored["matrix"]
        faces, polygons, loops = stored["triangles"], stored["polygons"], stored["loops"]
    bary = np.asarray(reg["barycentric"])
    corners = faces[source_id]
    need(corners.tolist() == reg["source_vertices"] and loops[source_id].tolist() == reg["source_corner_loops"]
         and int(polygons[source_id]) == reg["source_polygon"]
         and np.count_nonzero(polygons == polygons[source_id]) == 1,
         "A native source triangle must be uniquely ray-identified")
    need(np.min(bary) > 0 and abs(np.sum(bary)-1) < 1e-12, "The fixed witness must lie in the open source triangle")
    axis = np.asarray(reg["view_direction_outward"], dtype=np.float64)
    axis /= np.linalg.norm(axis)
    mm = reg["units_m"]*1000
    nominal = np.asarray(read(reference["path"])["positions_world"])
    gap = (nominal[corners]-world[corners])@axis*mm
    need((gap > .105).all(), "All three registered center corners require actual outward motion")
    a = bary@world[corners]
    # Only the 032 task's declared half-center change qualifies the new camera.
    # This forecast doesn't use the proposed field or any generated candidate.
    steps = (gap[:, None]*.5*axis/mm)@np.linalg.inv(transform[:3,:3]).T
    predicted = world.copy()
    predicted[corners] = (local[corners].astype(float)+steps).astype(np.float32)@transform[:3,:3].T+transform[:3,3]
    b = bary@predicted[corners]
    angle = config["views"]["target_angle"]
    size = config["size"]
    original = pixels(a, b, angle, size)
    need(in_bounds(original["points_full_xy"], angle["crop"]).all(), "Center witness outside fixed original detail crop")
    cameras = basis(angle)
    ray_forecast = {key: open_face_estimate(mesh, faces, source_id, bary, cameras, axis)
                    for key, mesh in (("accepted", world), ("nominal_center_half", predicted))}
    mark = {"triangle": source_id, "polygon": int(polygons[source_id]), "vertices": corners.tolist(),
            "corner_loops": loops[source_id].tolist(), "barycentric": bary.tolist()}
    config["first_view_set"] = "complete"
    config["regional_sampling"] = {"markers": [mark], "outward": axis.tolist()}
    original_landmarks = {"protected_lower_lid": reg["hard_regions"]["lower_lid"],
                          "allowed_transition": reg["transition_vertices"]}

    def bounds(pose, rect):
        return {key: int(in_bounds(predicted_pixels(world[rows], pose, size), rect).sum())
                for key, rows in original_landmarks.items()}

    selected_views = ["complete"]
    close = None
    # Preserve the real 031 optical span and oblique basis on the one source
    # needing a near view. Center the same lens at the previously accepted face.
    if name == "richie":
        fixed_prior_span = config["closeup"]["scale"]
        need(abs(fixed_prior_span*mm-72.) < 1e-7, "Original independently qualified 72 mm optic differs")
        config["closeup"] = {"center_triangle": source_id, "target": a.tolist(), "scale": fixed_prior_span,
                             **config["regional_sampling"]}
        near_pose = {**angle, "target": a.tolist(), "scale": fixed_prior_span, "crop": None}
        close = {**pixels(a, b, near_pose, size), "span_mm": fixed_prior_span*mm,
                 "landmark_projected_vertex_counts": bounds(near_pose, [0, 0, size, size])}
        selected_views.append("closeup")
    else:
        config.pop("closeup", None)
    qualified = (close or original)["motion_native_px"] >= 2
    path = out/(name.upper()+"_VISUAL.json")
    write(path, config)
    return {"visual": pin(path), "same_registration": public["registration"], "same_reference": reference,
            "accepted_medium_native": intake["accepted_native"]["arrays"], "reverted_031_native_proof": pin(end_path),
            "reverted_031_selected_request": pin(selected_path), "accepted_geometry_sha256": selected["evaluated_geometry_sha256"],
            "accepted_shape_key_coordinate_sha256": selected["shape_key_coordinate_sha256"],
            "original_visual_031": intake["regional_visual"], "required_views": selected_views, "native_marker": mark,
            "accepted_anchor_world": a.tolist(), "center_half_forecast_world": b.tolist(),
            "accepted_anchor_residual_mm": float(bary@gap),
            "nominal_half_shift_mm_by_corner": (gap*.5).tolist(),
            "static_source_object_open_triangle_prediction": ray_forecast,
            "original_oblique": {**original, "landmark_projected_vertex_counts": bounds(angle, angle["crop"])},
            "optical_near": close, "predicted_minimum_sampling": bool(qualified)}


def freeze(out):
    out.mkdir(parents=True, exist_ok=False)
    cases = {name: freeze_case(name, out) for name in CASES}
    write(out/"FROZEN.json", {"contract": CONTRACT, "cases": cases,
          "minimum_native_pixel_motion": 2, "geometry_for_optics": "Actual reverted 031 medium at original registration.",
          "camera_comparison": "Use the same trusted original optics and one near camera across true minimum and surface modes.",
          "forecast_scope": "Only the three source corners projected at the declared half-residual; actual source rays, motion and same-crop raw pixels must still be proven by ordinary Blender.",
          "landmark_scope": "Projected counts stand for framing only. Actual original renders must show the relation to the lid and cheek."})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=FREEZE)
    args = parser.parse_args()
    freeze(args.output.resolve())
