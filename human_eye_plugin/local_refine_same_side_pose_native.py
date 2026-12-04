"""Verify read-only same-index history against the actual posed scene."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter_ns

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_native as native
from .local_refine_same_side import rebase
from .local_refine_surface_target_native import _subject


def _history(reference, observed):
    path = Path(reference["path"]).resolve(strict=True)
    with path.open("rb") as stream:
        blob = stream.read(reference["bytes"] + 1)
    native.require(len(blob) == reference["bytes"] and sha256(blob).hexdigest() == reference["sha256"],
                   "same_side_historical_source_changed")
    with np.load(BytesIO(blob), allow_pickle=False) as arrays:
        native.require(set(arrays.files) == {"world_mm", "faces"}, "same_side_historical_source_arrays_invalid")
        points, faces = arrays["world_mm"], arrays["faces"]
    native.require(points.shape == observed["world"].shape and np.isfinite(points).all()
                   and faces.dtype.kind in "iu" and np.array_equal(faces, observed["triangles"]),
                   "same_side_historical_native_correspondence_invalid")
    return points.astype(np.float64, copy=False)


def _visible_rows(spec, obj, mesh, history, config, cameras, metres):
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    scale = metres * 1000.
    vertices = mesh["world"]
    faces = mesh["triangles"]
    polygon = mesh["polygons"]
    history_world = history / scale
    reference = BVHTree.FromPolygons(history_world.tolist(), faces.tolist(), all_triangles=True)
    epsilon = config["repeat_mm"] / scale
    selected = np.zeros(len(vertices), dtype=bool)
    for name in ("fit", "held", "evaluate"):
        rows = config[name]
        native.require(all(0 <= index < len(vertices) for index in rows), "same_side_native_domain_outside_source")
        selected[rows] = True
    valid = np.zeros(len(vertices), dtype=bool)
    witness = np.full(len(vertices), -1, dtype=np.intp)
    slot_faces = np.isin(mesh["slots"], config["observation"]["skin_material_slots"])
    for corner in range(3):
        rows = np.flatnonzero(selected[faces[:, corner]] & ~valid[faces[:, corner]] & slot_faces)
        for ordinal, face in enumerate(rows):
            if ordinal % 32 == 0:
                native.guard_deadline(spec)
            index = faces[face, corner]
            if valid[index]:
                continue
            # Verify an interior point of the same incident face, avoiding ambiguous edge hits.
            point = .982 * vertices[index] + .018 * vertices[faces[face]].mean(axis=0)
            old = .982 * history_world[index] + .018 * history_world[faces[face]].mean(axis=0)
            for camera in cameras:
                xy = camera.pixels(point)
                old_xy = camera.pixels(old)
                if np.any(xy < 0.) or np.any(xy >= camera.size) or np.any(old_xy < 0.) or np.any(old_xy >= camera.size):
                    break
                hit, local, normal, current_polygon, owner, _ = camera.ray(scene, graph, xy)
                if (not hit or owner.original != obj or current_polygon != polygon[face]
                        or np.asarray(normal) @ camera.back < .25 or np.linalg.norm(np.asarray(local) - point) > epsilon):
                    break
                old_location, old_normal, old_face, _ = reference.ray_cast(
                    Vector(camera.origin(old_xy)), camera.direction, coarse.FAR)
                if (old_location is None or old_face != face or np.asarray(old_normal) @ camera.back < .25
                        or np.linalg.norm(np.asarray(old_location) - old) > epsilon):
                    break
            else:
                valid[index] = True
                witness[index] = face
    return valid, witness


def _points(detail, current, historical, frame, mask, witness, forecast, supported):
    if detail not in {"horizontal", "vertical"} or not mask.any():
        return None
    indices = np.flatnonzero(mask)
    xyz = current[indices] @ frame
    axis = 0 if detail == "horizontal" else 1
    cross = 1 - axis
    along = xyz[:, axis] if axis == 0 else -xyz[:, axis]
    line_center = np.median(xyz[:, cross])
    # Report native witness positions nearest the section for inspection. Even
    # the closest point remains an off-line sample wherever its offset is nonzero.
    selected = np.argsort(np.abs(xyz[:, cross] - line_center), kind="stable")[:12]
    selected = selected[np.argsort(along[selected], kind="stable")]
    samples = []
    for pos in selected:
        index = indices[pos]
        samples.append({"source_vertex": int(index), "source_triangle": int(witness[index]),
                        "along_mm": float(along[pos]), "across_mm": float(xyz[pos, cross] - line_center),
                        "current_depth_mm": float(xyz[pos, 2]),
                        "old_depth_mm": float(historical[index] @ frame[:, 2]),
                        "transferred_depth_mm": float(forecast["transported_depth"][index]) if supported else None})
    return {"orientation": detail, "positive_along": "image_right" if axis == 0 else "cheekward",
            "samples": samples, "scope": "nearby_native_material_witnesses",
            "continuous_section_and_slope_unverified": True}


def dispatch(spec, host=None):
    started = perf_counter_ns()
    native.guard_deadline(spec)
    path, _ = native.isolated_file(spec)
    disk_hash = native.file_hash(path)
    native.require(disk_hash == spec["expected_input_sha256"], "same_side_armed_scene_changed")
    config = spec["same_side_review"]
    obs = config["observation"]
    scene = bpy.context.scene
    units = float(scene.unit_settings.scale_length)
    native.require([scene.frame_current, scene.frame_subframe] == obs["frame"] and units == obs["units_m"],
                   "same_side_current_frame_or_scale_changed")
    obj = scene.objects.get(obs["object_name"])
    native.require(obj is not None and obj.type == "MESH" and obj.visible_get(), "same_side_skin_source_missing")
    mesh = _subject(obj, bpy.context.evaluated_depsgraph_get())
    historical = _history(config["history"], mesh)
    front, oblique = (coarse.Camera(obs["cameras"][name]) for name in ("front", "oblique"))
    frame = np.column_stack((front.right, front.up, front.back))
    current = mesh["world"] * units * 1000.
    valid, witness = _visible_rows(spec, obj, mesh, historical, config, (front, oblique), units)
    domains = {}
    for name in ("fit", "held", "evaluate"):
        mask = np.zeros(len(current), dtype=bool)
        mask[config[name]] = True
        domains[name] = mask & valid
    forecast, readout = rebase(current, historical, frame, domains["fit"], domains["held"],
                               domains["evaluate"], config["repeat_mm"])
    supported = (forecast is not None and forecast["supported"] and config["pose_hint"] == "same_pose")
    signature = native.fingerprint([disk_hash, mesh["geometry"], config, valid.tolist(), witness.tolist(),
                                    native.frame_identity(scene), native.scene_manifest(scene),
                                    coarse._appearance(scene, obj, mesh["geometry"])])
    ref = "same-side:" + signature
    native.require(spec.get("assessment_ref", ref) == ref, "same_side_assessment_expired_rescan")
    base = {"op": "measure_same_side_surface", "session_id": spec["session_id"], "assessment_ref": ref}
    report = {"status": "assessed", "assessment_ref": ref, "observation_ref": ref, "writes": 0,
              "execution_authority": False, "allow_action": False, "source_object": obj.name,
              "source_pose": obs["frame"], "armed_source_file_sha256": disk_hash,
              "source_geometry_sha256": mesh["geometry"], "historical_file_sha256": config["history"]["sha256"],
              "historical_pose_relationship": config["pose_hint"],
              "measurements": readout, "target_depth_supported": supported,
              "decision": "conditional_surface_only" if supported else "keep_current_target_uncertain",
              "scope": {k: {"declared": len(config[k]), "confirmed_two_view_native_points": int(v.sum())}
                        for k,v in domains.items()},
              "next_requests": {"horizontal": {**base, "detail": "horizontal"},
                                "vertical": {**base, "detail": "vertical"},
                                "overview": {**base, "pictures": "overview"}}}
    section = _points(spec.get("detail", "summary"), current, historical, frame,
                      domains["evaluate"], witness, forecast, supported)
    if section is not None:
        report["near_section_samples"] = section
    if spec.get("pictures") == "overview":
        imgs, cost = coarse._frames(spec, obj, obs, None, signature)
        report.update(_coarse_eye_images=imgs, image_work=cost)
    native.guard_deadline(spec)
    native.require(native.file_hash(path) == disk_hash, "same_side_armed_scene_changed")
    report["wall_ns"] = perf_counter_ns() - started
    return report
