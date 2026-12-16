"""Read actual rig evaluations and preserve the live scene around sampled poses."""
from hashlib import sha256
from math import floor
from pathlib import Path
from time import perf_counter_ns

import bpy
import numpy as np

from . import local_refine_contact as contact
from . import local_refine_native as native
from . import local_refine_visual as visual
from .local_refine_coarse_eye_native import Camera
from .posed_garment_contact_relation import inspect_pose


ROLES = ("sleeve", "arm")


def require(value, reason):
    native.require(value, "posed_contact_" + reason)


def _pinned(pin):
    path = Path(pin["path"])
    require(path.resolve(strict=True) == path and native.file_hash(path) == pin["sha256"], "registered_file_changed")
    return path


def _parts(config):
    scene = bpy.context.scene
    require(scene.name == config["scene"] and scene.unit_settings.scale_length == config["units_m"]
            and scene.render.fps / scene.render.fps_base == config["fps"], "scene_frame_units_or_timebase_changed")
    subjects = {role: scene.objects.get(config["objects"][role]) for role in ROLES}
    require(all(obj and obj.type == "MESH" and not obj.library and not obj.data.library and obj.visible_get()
                for obj in subjects.values()), "registered_mesh_unavailable")
    rig = scene.objects.get(config["rig"]) if config["rig"] else None
    if config["rig"]:
        action = rig.animation_data.action if rig and rig.animation_data else None
        require(rig and rig.type == "ARMATURE" and action and action.name == config["action"],
                "registered_armature_action_changed")
        require(all(any(m.type == "ARMATURE" and m.object == rig and m.show_viewport for m in obj.modifiers)
                    for obj in subjects.values()), "registered_deformation_link_changed")
    return scene, subjects, rig


def _registration(config):
    p = _pinned(config["registration"])
    require(p.stat().st_size <= 512 * 1024, "native_part_registration_size_unverified")
    parts = {}
    with np.load(p, allow_pickle=False) as data:
        for role in ROLES:
            tables = {kind: data[f"{role}_{kind}"] for kind in ("rows", "triangles", "polygons")}
            rows = tables["rows"]
            require(all(table.dtype.kind in "ui" and not np.any(table < 0) and not np.any(table > 750_000)
                        for table in tables.values()) and rows.ndim == 1 and 0 < len(rows) <= 2000
                    and len(np.unique(rows)) == len(rows) and tables["triangles"].shape == (len(rows), 3)
                    and tables["polygons"].shape == (len(rows),), "archived_part_mapping_layout_unverified")
            parts[role] = tables
    if config["objects"]["sleeve"] == config["objects"]["arm"]:
        require(not np.intersect1d(parts["sleeve"]["rows"], parts["arm"]["rows"]).size
                and not np.intersect1d(parts["sleeve"]["triangles"], parts["arm"]["triangles"]).size,
                "part_scope_intersects")
    return parts


def _mesh(mesh):
    mesh.calc_loop_triangles()
    require(0 < len(mesh.vertices) <= 500_000 and 0 < len(mesh.loop_triangles) <= 750_000, "evaluated_mesh_size_unverified")
    return {"points": contact._rows(mesh.vertices, "co", 3, np.float32).astype(np.float64),
            "triangles": contact._rows(mesh.loop_triangles, "vertices", 3, np.int32),
            "loops": contact._rows(mesh.loop_triangles, "loops", 3, np.int32),
            "polygons": contact._rows(mesh.loop_triangles, "polygon_index", 1, np.int32)[:, 0]}


def _match(mesh, table):
    rows = table["rows"]
    require(int(rows.max()) < len(mesh["triangles"]) and np.array_equal(mesh["triangles"][rows], table["triangles"])
            and np.array_equal(mesh["polygons"][rows], table["polygons"]), "archived_native_part_mapping_changed")


def _pose(subjects, membership):
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    records = {}
    digest = sha256()
    for role in ROLES:
        owner = subjects[role]
        if owner.name not in records:
            obj = owner.evaluated_get(graph)
            records[owner.name] = {**_mesh(obj.data), "object": owner.name,
                                   "matrix": np.array(obj.matrix_world, dtype=np.float64)}
        record = records[owner.name]
        _match(record, membership[role])
        require(np.isfinite(record["points"]).all() and np.isfinite(record["matrix"]).all()
                and np.array_equal(record["matrix"][3], (0, 0, 0, 1))
                and np.linalg.det(record["matrix"][:3, :3]) != 0., "evaluated_affine_unverified")
        digest.update(record["points"].astype("<f4", copy=False).tobytes())
        digest.update(record["matrix"].astype("<f8", copy=False).tobytes())
    return {role: records[subjects[role].name] for role in ROLES}, digest.hexdigest(), scene.frame_current_final


def _curve(value):
    points = value.keyframe_points
    sample = value.sampled_points
    count = len(points) + len(sample)
    require(count <= 500_000, "action_curve_scope_unverified")
    arrays = [contact._rows(points, attr, 2, np.float32).tobytes() for attr in ("co", "handle_left", "handle_right")]
    arrays.append(contact._rows(sample, "co", 2, np.float32).tobytes())
    return [value.data_path, value.array_index, value.mute, value.extrapolation,
            [sha256(array).hexdigest() for array in arrays],
            [[p.interpolation, p.easing, p.handle_left_type, p.handle_right_type, p.amplitude, p.back, p.period]
             for p in points],
            [visual._properties(modifier) for modifier in value.modifiers]]


def _animation(owner):
    animation = owner.animation_data if owner is not None else None
    if not animation:
        return None
    action = animation.action
    slots = []
    if action is not None:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", ()):
                    slots.append([layer.name, bag.slot_handle, [_curve(row) for row in bag.fcurves]])
    return [None if action is None else [action.name, str(action.session_uid), visual._properties(action), slots],
            animation.action_slot_handle, animation.use_nla,
            [visual._properties(track) for track in animation.nla_tracks],
            [_curve(row) for row in animation.drivers]]


def _scene_stamp(scene, subjects, rig, membership):
    native_meshes, actual, _ = _pose(subjects, membership)
    control = None if rig is None else [rig.name, str(rig.session_uid), _animation(rig),
        [[bone.name, [list(line) for line in bone.matrix], [list(line) for line in bone.matrix_basis]]
         for bone in rig.pose.bones]]
    data = []
    for role in ROLES:
        obj = subjects[role]
        mesh = _mesh(obj.data)
        _match(mesh, membership[role])
        material = contact._rows(obj.data.polygons, "material_index", 1, np.int32)
        data.append([role, obj.name, str(obj.session_uid), obj.data.name,
                     [sha256(mesh[key].tobytes()).hexdigest() for key in mesh],
                     sha256(material.tobytes()).hexdigest(), [slot.name for slot in obj.material_slots],
                     native.key_state(obj), _animation(obj), _animation(obj.data.shape_keys),
                     [[m.name, m.type, m.show_viewport] for m in obj.modifiers],
                     sha256(native_meshes[role]["polygons"].tobytes()).hexdigest()])
    outside = []
    for obj in sorted(scene.objects, key=lambda item: item.name_full):
        if obj.type == "MESH" and obj not in subjects.values():
            points = contact._rows(obj.data.vertices, "co", 3, np.float32)
            outside.append([obj.name, sha256(points.tobytes()).hexdigest()])
    return native.fingerprint([[scene.frame_current, scene.frame_subframe], native.scene_manifest(scene),
                               actual, data, control, outside])


def _photo(spec, row, pose_sha):
    if row["pose_sha256"] != pose_sha:
        return None, "registered_pose_image_no_longer_matches"
    try:
        image = visual.image_pin(_pinned(row["file"]))
        require([image["width"], image["height"]] == row["camera"]["full_resolution"], "photo_size_mismatch")
    except (OSError, ValueError) as exc:
        return None, str(exc)
    return {**image, "frame": row["frame"], "view": row["role"],
            "role": "frame_" + str(row["frame"]).replace(".", "p") + "_" + row["role"],
            "state": "registered_pose", "pose_sha256": pose_sha, "camera": row["camera"]}, None


def _first_layers(scene, camera_record, witnesses, units):
    cam = Camera(camera_record)
    graph = bpy.context.evaluated_depsgraph_get()
    result = []
    for index, row in enumerate(witnesses):
        # The contact point is shared by two surface owners. A ray may report
        # either, or another foreground surface before the registered point.
        point = np.array(row["sleeve"]["point_world_m"]) / units
        xy = cam.pixels(point)
        if np.any(xy < 0) or np.any(xy >= cam.size):
            result.append({"witness_index": index, "status": "outside_this_photo"})
            continue
        hit, at, _, poly, owner, _ = cam.ray(scene, graph, xy)
        gap_mm = float((np.asarray(at) - point) @ cam.back * units * 1000) if hit else None
        if gap_mm is None:
            state = "first_layer_unresolved"
        elif gap_mm > .025:
            state = "registered_witness_behind_visible_surface"
        elif abs(gap_mm) <= .025:
            same_face = any(row[role]["object"] == owner.original.name and row[role]["polygon"] == poly for role in ROLES)
            state = "coincident_depth_first_surface_only" if same_face else "ambiguous_coincident_layer"
        else:
            state = "first_layer_unresolved"
        result.append({"witness_index": index, "status": state, "pixel": xy.tolist(), "outside_tolerance_mm": .025,
                       "first_hit_object": owner.original.name if hit else None, "first_hit_polygon": int(poly) if hit else None,
                       "first_hit_in_front_mm": gap_mm})
    return result


def _sample(spec, scene, subjects, parts, frame):
    config = spec["posed_garment_contact"]
    started = perf_counter_ns()
    native.guard_deadline(spec)
    f = floor(frame)
    scene.frame_set(f, subframe=frame - f)
    bpy.context.view_layer.update()
    real, stamp, current_frame = _pose(subjects, parts)
    require(abs(current_frame - frame) < 1e-6, "evaluated_unexpected_time")
    result = inspect_pose(real, {role: parts[role]["rows"].tolist() for role in ROLES}, config["units_m"],
                          lambda _stage: native.guard_deadline(spec))
    views, photos = [], []
    for row in config["photos"]:
        if row["frame"] != frame:
            continue
        photo, reason = _photo(spec, row, stamp)
        layer = _first_layers(scene, row["camera"], result["witnesses"], config["units_m"]) if photo else []
        views.append({"view": row["role"], "photo_status": "registered_pose" if photo else "unknown",
                      "reason": reason, "first_layers": layer, "only_geometry_establishes_relation": True})
        if photo:
            photos.append(photo)
    return {**result, "frame": frame, "pose_sha256": stamp, "captured_views": views,
            "elapsed_ns": perf_counter_ns() - started}, photos


def _bounded_range(spec, schedule):
    beginning, ending = spec.get("start_frame", schedule[0]), spec.get("end_frame", schedule[-1])
    requested = [frame for frame in schedule if beginning <= frame <= ending]
    partition = sorted({beginning, ending, *requested})
    gaps = [{"open_between": [a, b], "status": "unobserved"} for a, b in zip(partition, partition[1:])]
    absent_endpoints = [frame for frame in {beginning, ending} if frame not in requested]
    return [beginning, ending], requested, gaps, sorted(absent_endpoints)


def _findings(samples):
    result = []
    for sample in samples:
        witnesses = sample["witnesses"]
        panel = {"frame": sample["frame"], "status": sample["status"], "pair_coverage_complete": sample["pair_coverage"]["complete"],
                 "crossing_pairs": sample["crossing_pairs"], "boundary_touch_pairs": sample["boundary_touch_pairs"],
                 "coplanar_overlap_pairs": sample["coplanar_overlap_pairs"], "clearance": sample["clearance"],
                 "native_pairs": [[row["sleeve"]["triangle"], row["arm"]["triangle"], row["relation"]] for row in witnesses]}
        first = next((row for row in witnesses if row["relation"] == "transverse_crossing"), None)
        if first is not None:
            fields = ("object", "triangle", "polygon", "point_world_m", "barycentric")
            panel["example"] = {role: {field: first[role][field] for field in fields} for role in ROLES}
            panel["example"]["edge_proof"] = first["edge_proof"]
        panel["camera_first_layers"] = [
            {"view": view["view"],
             "witnesses_behind_first_surface": sum(row["status"] == "registered_witness_behind_visible_surface"
                                                   for row in view["first_layers"]),
             "checked_witnesses": len(view["first_layers"])} for view in sample["captured_views"]]
        result.append(panel)
    return result


def dispatch(spec, _host):
    config = spec["posed_garment_contact"]
    began = perf_counter_ns()
    native.guard_deadline(spec)
    original, _ = native.isolated_file(spec)
    require(native.file_hash(original) == spec["expected_input_sha256"], "opened_archive_bytes_changed")
    scene, subjects, rig = _parts(config)
    parts = _registration(config)
    before = _scene_stamp(scene, subjects, rig, parts)
    sessions = bpy.app.driver_namespace.setdefault("human_eye_posed_contact_v1", {})
    key = spec["session_id"]
    if spec["op"] in {"prepare_garment_repair", "preview_garment_repair", "revert_garment_repair"}:
        require("repair" in config, "repair_scope_unavailable")
        from .posed_garment_repair_native import dispatch_repair

        return dispatch_repair(spec, scene, subjects, rig, parts, before, sessions.get(key), original)
    if spec["op"] == "view_garment_contact":
        stored = sessions.get(key)
        require(stored and stored["report"]["observation_ref"] == spec["observation_ref"] and stored["context"] == before,
                "observation_reference_stale_or_unknown")
        for row in stored["photos"]:
            path = _pinned({key: row[key] for key in ("path", "sha256")})
            require(visual.image_pin(path)["sha256"] == row["sha256"], "observation_photo_changed")
        return {**stored["report"], "_posed_contact_images": stored["photos"], "reused_observation": True}
    sessions.pop(key, None)
    original_frame, original_subframe = scene.frame_current, scene.frame_subframe
    window, requested, gaps, missing = _bounded_range(spec, config["schedule"])
    samples, photos = [], []
    try:
        for frame in requested:
            if perf_counter_ns() >= spec["deadline_ns"]:
                break
            item, pictures = _sample(spec, scene, subjects, parts, frame)
            samples.append(item)
            photos.extend(pictures)
    finally:
        if (scene.frame_current, scene.frame_subframe) != (original_frame, original_subframe):
            scene.frame_set(original_frame, subframe=original_subframe)
            bpy.context.view_layer.update()
        require(before == _scene_stamp(scene, subjects, rig, parts)
                and native.file_hash(original) == spec["expected_input_sha256"], "readback_original_live_state_unverified")
    observed = [row["frame"] for row in samples if row["status"] == "observed"]
    incomplete = sorted(set(requested) - set(observed))
    ref = native.token("posed-contact")
    report = {"status": "posed_contact_observed" if samples and not incomplete and not missing else "posed_contact_partial",
              "observation_ref": ref, "read_only": True, "writes": 0,
              "source": {"scene": config["scene"], "action": config["action"], "rig": config["rig"],
                         "objects": config["objects"], "fps": config["fps"], "units_m": config["units_m"],
                         "source_file_sha256": spec["expected_input_sha256"],
                         "part_registration_sha256": config["registration"]["sha256"],
                         "native_faces": {role: len(parts[role]["rows"]) for role in ROLES}},
              "coverage": {"requested_range": window, "frozen_registered_frames": config["schedule"],
                           "scheduled_in_range": requested, "complete_samples": observed, "unresolved_samples": incomplete,
                           "unobserved_endpoints": missing, "between_samples": gaps, "continuous_check": False},
              "scene_restoration": {"frame": original_frame, "subframe": original_subframe, "exact_state_verified": True},
              "limitations": {"cloth_thickness": "unknown", "solid_penetration_depth": "unknown",
                              "repair_amount": "unknown", "exact_first_contact_time": "unknown",
                              "source_scope": "only the registered sleeve and bare-arm faces",
                              "clock": "read from this live Blender; pose images are independently captured originals"},
              "sample_findings": _findings(samples),
              "native_wall_ns": perf_counter_ns() - began,
              "next_requests": {"open_originals": {"op": "view_garment_contact", "session_id": key, "observation_ref": ref}},
              "samples": samples}
    sessions[key] = {"report": report, "context": before, "photos": photos}
    return {**report, "_posed_contact_images": photos if spec.get("include_originals") else []}
