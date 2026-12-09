"""Native 096 scoring in a distinct Blender process, with no candidate imports."""
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from stage096 import arrays, mesh_rows, pin, save
from oracle095 import EDGES, EPS_METRES, crossing, min_distances, upper_separation_bound

LAYER = "Human Eye Pose-local Sleeve Trial"
ENABLED = "Human Eye Pose-local Sleeve Trial Enabled"
PLAN = HERE / "ORACLE_PLAN.json"


def digest_array(array):
    return sha256(np.asarray(array).tobytes()).hexdigest()


def digest_json(item):
    return sha256(json.dumps(item, sort_keys=True, ensure_ascii=False,
                             allow_nan=False).encode("utf-8")).hexdigest()


def key_points(block):
    points = np.empty((len(block.data), 3), dtype="<f4")
    block.data.foreach_get("co", points.ravel())
    return digest_array(points)


def fcurve(curve):
    driver = getattr(curve, "driver", None)
    values = {"path": curve.data_path, "index": curve.array_index,
              "group": None if curve.group is None else curve.group.name,
              "muted": curve.mute, "extrapolation": curve.extrapolation,
              "keys": [(list(k.co), list(k.handle_left), list(k.handle_right), k.interpolation,
                        k.easing, k.handle_left_type, k.handle_right_type, k.amplitude,
                        k.back, k.period) for k in curve.keyframe_points],
              "samples": [list(p.co) for p in curve.sampled_points],
              "modifiers": [rna_properties(m) for m in curve.modifiers]}
    if driver is not None:
        values["driver"] = {
            "type": driver.type, "expression": driver.expression,
            "use_self": driver.use_self,
            "variables": [(v.name, v.type, [rna_properties(t) for t in v.targets])
                          for v in driver.variables],
        }
    return values


def rna_properties(item):
    record = {}
    for prop in item.bl_rna.properties:
        if prop.identifier in ("rna_type", "error_location", "error_rotation", "is_valid"):
            continue
        value = getattr(item, prop.identifier)
        if prop.type in ("ENUM", "STRING", "INT", "BOOLEAN", "FLOAT"):
            if getattr(prop, "is_array", False):
                value = list(value)
            elif isinstance(value, set):
                value = sorted(value)
            record[prop.identifier] = value
        elif prop.type == "POINTER" and (value is None or isinstance(value, bpy.types.ID)):
            record[prop.identifier] = None if value is None else [value.bl_rna.identifier, value.name]
    return record


def actions():
    output = {}
    for action in bpy.data.actions:
        layers = []
        for layer in action.layers:
            slots = []
            for strip in layer.strips:
                channelbags = getattr(strip, "channelbags", ())
                slots.append([(bag.slot_handle, [fcurve(curve) for curve in bag.fcurves])
                              for bag in channelbags])
            layers.append((layer.name, slots))
        old = [fcurve(curve) for curve in getattr(action, "fcurves", ())] if not layers else []
        output[action.name] = digest_json({
            "layers": layers, "legacy": old,
            "slots": [(s.identifier, s.handle, s.target_id_type) for s in action.slots],
            "settings": [action.use_frame_range, action.frame_start, action.frame_end, action.use_cyclic],
        })
    return output


def drivers(block, omit=()):
    animation = block.animation_data
    if animation is None:
        return None
    return {"action": animation.action.name if animation.action else None,
            "slot": animation.action_slot.identifier if animation.action_slot else None,
            "nla": [(track.name, track.mute,
                     [(strip.name, strip.action.name if strip.action else None, rna_properties(strip))
                      for strip in track.strips]) for track in animation.nla_tracks],
            "drivers": [fcurve(curve) for curve in animation.drivers if curve.data_path not in omit]}


def original_structure(actor, rig, layer_name=None):
    mesh = actor.data
    mesh_tris, tri_polys = mesh_rows(mesh)
    original_coords = np.empty((len(mesh.vertices), 3), dtype="<f4")
    mesh.vertices.foreach_get("co", original_coords.ravel())
    shades = (digest_array(np.asarray([p.use_smooth for p in mesh.polygons], dtype="<i1")),
              digest_array(np.asarray([p.material_index for p in mesh.polygons], dtype="<i4")))
    group_weights = [[(g.group, g.weight) for g in v.groups] for v in mesh.vertices]
    keys = mesh.shape_keys
    existing_keys = [] if keys is None else [
        [item.name, item.relative_key.name if item.relative_key else None, key_points(item),
         item.mute, item.slider_min, item.slider_max, item.vertex_group, item.interpolation,
         item.lock_shape]
        for item in keys.key_blocks if item.name != layer_name
    ]
    omit = () if layer_name is None else (f'key_blocks["{layer_name}"].value',)
    action = actions()
    bones = [[b.name, b.parent.name if b.parent else None, [list(row) for row in b.matrix_local],
              list(b.head_local), list(b.tail_local), b.use_deform, b.bbone_segments,
              b.use_inherit_rotation, b.inherit_scale] for b in rig.data.bones]
    rest = {"mesh_topology": digest_array(mesh_tris), "mesh_polygons": digest_array(tri_polys),
            "mesh_positions": digest_array(original_coords), "mesh_shading": list(shades),
            "vertex_names_and_weights": digest_json([[v.name for v in actor.vertex_groups], group_weights]),
            "base_shape_keys": digest_json(existing_keys), "existing_actions": action,
            "bone_rest": digest_json(bones), "rig_drivers": digest_json(drivers(rig)),
            "actor_drivers": digest_json(drivers(actor)),
            "shape_key_drivers": digest_json(None if keys is None else drivers(keys, omit)),
            "modifiers": digest_json([rna_properties(m) for m in actor.modifiers]),
            "other_native_objects": digest_json([[obj.name, obj.type, obj.data.name if obj.data else None]
                                              for obj in sorted(actor.users_scene[0].objects,
                                                                key=lambda obj: obj.name)]),
            "source_actions_saved": len(action), "source_shape_keys_saved": len(existing_keys)}
    return rest


def set_frame(scene, frame):
    scene.frame_set(math.floor(frame), subframe=frame % 1)
    bpy.context.view_layer.update()
    return bpy.context.evaluated_depsgraph_get()


def snapshot(scene, actor, frame):
    graph = set_frame(scene, frame)
    native = actor.evaluated_get(graph)
    local, matrix = arrays(native)
    points = local.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
    return points


def aabb_candidates(a, b, bound):
    alo, ahi, blo, bhi = a.min(axis=1), a.max(axis=1), b.min(axis=1), b.max(axis=1)
    lefts = np.empty((len(a), len(b)), dtype=np.float64)
    sq = np.zeros_like(lefts)
    for axis in range(3):
        lefts[:] = np.maximum(alo[:, None, axis] - bhi[None, :, axis],
                              blo[None, :, axis] - ahi[:, None, axis])
        np.maximum(lefts, 0., out=lefts)
        sq += np.square(lefts, out=lefts)
    return np.argwhere(sq <= bound * bound)


def check_parts(points, registry):
    sleeve = points[registry["sleeve_triangles"]]
    arm = points[registry["arm_triangles"]]
    possibles = aabb_candidates(sleeve, arm, EPS_METRES)
    witnesses = []
    for i, j in possibles:
        hits = [(role, hit) for role, rows in [
            ("sleeve", crossing(sleeve[i], arm[j])), ("arm", crossing(arm[j], sleeve[i]))
        ] for hit in rows]
        if hits:
            witnesses.append({"sleeve_triangle": int(registry["sleeve_rows"][i]),
                              "sleeve_polygon": int(registry["sleeve_polygons"][i]),
                              "arm_triangle": int(registry["arm_rows"][j]),
                              "arm_polygon": int(registry["arm_polygons"][j]),
                              "incidence": [{"crossing_edge_owner": role, **row} for role, row in hits]})
    if witnesses:
        return {"strict_crossing_pairs": witnesses, "classification": "strict_crossing",
                "gap_mm": 0., "aabb_at_contact": len(possibles)}
    bound = upper_separation_bound(sleeve, arm)
    candidates = aabb_candidates(sleeve, arm, bound)
    u, v = candidates.T
    distances = min_distances(sleeve[u], arm[v])
    winner = int(np.argmin(distances))
    i, j = candidates[winner]
    gap = float(np.sqrt(distances[winner]) * 1000)
    if gap < EPS_METRES * 1000:
        classification = "near_zero_touch_or_ambiguous"
    elif gap <= 1.:
        classification = "positive_near_gap"
    else:
        classification = "separated"
    return {"strict_crossing_pairs": [], "classification": classification, "gap_mm": gap,
            "aabb_at_contact": len(possibles), "aabb_at_attainable_bound": len(candidates),
            "minimum_triangles": [int(registry["sleeve_rows"][i]), int(registry["arm_rows"][j])]}


def cross_neighbors(points, tris, incident):
    all_faces = points[tris]
    low, high = all_faces.min(axis=1), all_faces.max(axis=1)
    witnesses = {}
    for i in incident:
        possible = ((high >= low[i] - EPS_METRES) & (low <= high[i] + EPS_METRES)).all(1)
        possible &= ~np.isin(tris, tris[i]).any(axis=1)
        for j in np.flatnonzero(possible):
            pair = tuple(sorted((int(i), int(j))))
            if pair in witnesses:
                continue
            a, b = pair
            rows = [(owner, hit) for owner, hits in [
                (a, crossing(all_faces[a], all_faces[b])), (b, crossing(all_faces[b], all_faces[a]))
            ] for hit in hits]
            if rows:
                witnesses[pair] = [{"owner_triangle": owner, **item} for owner, item in rows]
    return witnesses


def lengths(points, edges):
    return np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1)


def patch_shape(before, after, tris, incident):
    seed = tris[incident]
    edges = np.unique(np.sort(np.concatenate([seed[:, [i, j]] for i, j in EDGES]), axis=1), axis=0)
    edge_tuples = {tuple(row) for row in edges}
    fan = {pair: [] for pair in edge_tuples}
    adjacent = np.flatnonzero(np.isin(tris, np.unique(seed)).any(axis=1))
    for x in adjacent:
        tri = tris[x]
        for l, r in EDGES:
            pair = tuple(sorted((int(tri[l]), int(tri[r]))))
            if pair in fan:
                fan[pair].append(int(x))
    av, bv = before[tris], after[tris]
    normal_a = np.cross(av[:, 1] - av[:, 0], av[:, 2] - av[:, 0])
    normal_b = np.cross(bv[:, 1] - bv[:, 0], bv[:, 2] - bv[:, 0])
    area_a, area_b = np.linalg.norm(normal_a, axis=1), np.linalg.norm(normal_b, axis=1)
    old, new = lengths(before, edges), lengths(after, edges)
    good_edges = old > EPS_METRES
    pairs = [ids for ids in fan.values() if len(ids) == 2]
    bad_fans = [list(edge) for edge, ids in fan.items() if len(ids) != 2]
    fold_change = []
    for l, r in pairs:
        if min(area_a[l], area_b[l], area_a[r], area_b[r]) <= EPS_METRES ** 2:
            continue
        da = (normal_a[l] @ normal_a[r]) / (area_a[l] * area_a[r])
        db = (normal_b[l] @ normal_b[r]) / (area_b[l] * area_b[r])
        angle_a = float(np.degrees(np.arccos(np.clip(da, -1., 1.))))
        angle_b = float(np.degrees(np.arccos(np.clip(db, -1., 1.))))
        fold_change.append({"triangles": [l, r], "before_deg": angle_a,
                            "after_deg": angle_b, "delta_deg": angle_b - angle_a})
    flips = np.einsum("ij,ij->i", normal_a[incident], normal_b[incident]) <= 0
    prior_surface = area_a[incident] > EPS_METRES ** 2
    now_surface = area_b[incident] > EPS_METRES ** 2
    return {"affected_incident_face_count": len(incident), "affected_edge_count": len(edges),
            "edge_ratio_range": [float(min(new[good_edges] / old[good_edges])),
                                 float(max(new[good_edges] / old[good_edges]))],
            "edge_length_change_mm_range": [float(min(new - old) * 1000), float(max(new - old) * 1000)],
            "new_degenerate_faces": incident[prior_surface & ~now_surface].tolist(),
            "flipped_tangent_faces": incident[flips & prior_surface].tolist(),
            "adjacent_normal_change_largest": max(fold_change, default=None, key=lambda x: abs(x["delta_deg"])),
            "edges_without_exactly_two_incident_faces": bad_fans,
            "adjacent_normal_comparisons": len(fold_change)}


def assert_registry(actor, registry):
    tris, poly = mesh_rows(actor.data)
    for role in ("sleeve", "arm"):
        rows = registry[role + "_rows"]
        assert np.array_equal(tris[rows], registry[role + "_triangles"])
        assert np.array_equal(poly[rows], registry[role + "_polygons"])
    return tris


def open_asset(path, entry, registry):
    bpm = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    assert bpm == {"FINISHED"}
    scene = bpy.context.scene
    actor = scene.objects[entry["objects"]["sleeve"]]
    assert scene.name == entry["scene"] and entry["objects"]["sleeve"] == entry["objects"]["arm"]
    assert len(actor.data.vertices) == entry["vertex_count"]
    assert scene.unit_settings.scale_length == 1. and scene.render.fps / scene.render.fps_base == entry["fps"]
    return scene, actor, scene.objects[entry["rig"]], assert_registry(actor, registry)


def frozen_frames(freeze):
    dense_grid = freeze["dense_grid"]
    start, end = float(dense_grid["start"]), float(dense_grid["end"])
    assert dense_grid["step"] == "1/128"
    dense = [start + offset / 128 for offset in range(round((end - start) * 128) + 1)]
    times = sorted(set(dense) | set(freeze["outside_window"]))
    return dense, times


def source_pass(entry, freeze, registry, output):
    start = time.perf_counter()
    source = Path(entry["blend"]["path"])
    assert pin(source) == entry["blend"]
    scene, actor, rig, native = open_asset(source, entry, registry)
    dense, frames = frozen_frames(freeze)
    require_arms = set(np.unique(registry["arm_triangles"]))
    structure = original_structure(actor, rig)
    index = []
    world = np.empty((len(frames), len(actor.data.vertices), 3), dtype=np.float64)
    for i, frame in enumerate(frames):
        world[i] = snapshot(scene, actor, frame)
        receipt = check_parts(world[i], registry)
        index.append({"frame": frame, "category": "dense" if frame in dense else "outside",
                      "measured_world_sha256": digest_array(world[i]), **receipt})
    assert pin(source) == entry["blend"]
    with (output / "BASE_WORLD.npy").open("xb") as archive:
        np.save(archive, world, allow_pickle=False)
    save(output / "BASELINE.json", {
        "frame_rows": index, "source_structure": structure, "fps": entry["fps"],
        "source": entry["blend"], "plan": pin(PLAN), "baseline_world": pin(output / "BASE_WORLD.npy"),
        "pid": os.getpid(), "registered_arm_vertices": len(require_arms),
        "blender_version": bpy.app.version_string, "wall_s": time.perf_counter() - start,
    })


def signed_normal_range(world, tris, changed, displacement):
    face = world[tris]
    normals = np.cross(face[:, 1] - face[:, 0], face[:, 2] - face[:, 0])
    components = []
    for v in changed:
        average = normals[(tris == v).any(axis=1)].sum(axis=0)
        scale = np.linalg.norm(average)
        if scale > 0.:
            components.append(float((displacement[v] @ average) * 1000 / scale))
    return [min(components), max(components)] if components else None


def contacts_delta(old, new, tris, incident):
    before = cross_neighbors(old, tris, incident)
    after = cross_neighbors(new, tris, incident)
    return {"before_count": len(before), "after_count": len(after),
            "added_pairs": [{"triangles": list(x), "incidence": after[x]} for x in sorted(after.keys() - before)],
            "retained_pairs": [list(x) for x in sorted(after.keys() & before)],
            "removed_pairs": [list(x) for x in sorted(before.keys() - after)]}


def speeds(original, selected, dense, focus, fps):
    if not len(focus):
        return {"evaluated_vertices": [], "frame_steps": len(dense) - 1}
    trajectories = [original[:, focus], selected[:, focus]]
    rate = fps / np.diff(dense)
    time_pairs = [list(map(float, pair)) for pair in zip(dense[:-1], dense[1:], strict=True)]
    velocity = [np.diff(data, axis=0) * rate[:, None, None] * 1000. for data in trajectories]
    acceleration = [np.diff(data, axis=0) for data in velocity]
    time_bands = [list(map(float, band)) for band in zip(dense[:-2], dense[1:-1], dense[2:], strict=True)]

    def largest(data, times):
        magnitudes = np.linalg.norm(data, axis=2)
        i, j = np.unravel_index(int(np.argmax(magnitudes)), magnitudes.shape)
        return {"mm_per_second": float(magnitudes[i, j]), "point": int(focus[j]),
                "frames": times[i], "xyz_mm_per_second": data[i, j].tolist()}

    return {"evaluated_vertices": focus.tolist(), "frame_steps": len(time_pairs),
            "frame_step_seconds": float((dense[1] - dense[0]) / fps),
            "peak_before": largest(velocity[0], time_pairs), "peak_after": largest(velocity[1], time_pairs),
            "peak_velocity_delta": largest(velocity[1] - velocity[0], time_pairs),
            "peak_adjacent_velocity_jump_before": largest(acceleration[0], time_bands),
            "peak_adjacent_velocity_jump_after": largest(acceleration[1], time_bands),
            "peak_change_in_adjacent_velocity_jump": largest(acceleration[1] - acceleration[0], time_bands)}


def read_trajectory(scene, actor, times):
    return np.asarray([snapshot(scene, actor, frame) for frame in times])


def cold_score(entry, freeze, registry, output, baseline_dir, asset):
    started = time.perf_counter()
    archive = json.loads((baseline_dir / "BASELINE.json").read_bytes())
    assert archive["source"] == entry["blend"] and archive["plan"] == pin(PLAN)
    assert archive["baseline_world"] == pin(baseline_dir / "BASE_WORLD.npy")
    original = np.load(baseline_dir / "BASE_WORLD.npy", mmap_mode="r", allow_pickle=False)
    dense, frames = frozen_frames(freeze)
    assert frames == [row["frame"] for row in archive["frame_rows"]]
    scene, actor, rig, tris = open_asset(asset, entry, registry)
    input_pin = pin(asset)
    shape = actor.data.shape_keys
    layer = None if shape is None else shape.key_blocks.get(LAYER)
    if layer is None or actor.get(ENABLED) != 1.:
        save(output / "READBACK.json", {"status": "selected_layer_or_enabled_value_missing",
                                        "file": input_pin, "pid": os.getpid(),
                                        "source": entry["blend"], "wall_s": time.perf_counter() - started})
        return
    after_structure = original_structure(actor, rig, layer.name)
    differences = {key: {"before": value, "after": after_structure[key]}
                   for key, value in archive["source_structure"].items() if after_structure[key] != value}
    key_local = np.empty((len(layer.data), 3), dtype="<f4")
    rel_local = np.empty_like(key_local)
    layer.data.foreach_get("co", key_local.ravel())
    layer.relative_key.data.foreach_get("co", rel_local.ravel())
    edited_key = np.flatnonzero((key_local != rel_local).any(axis=1))
    initial_selected = read_trajectory(scene, actor, frames)
    actor[ENABLED] = 0.
    actor.update_tag()
    shape.update_tag()
    inactive = read_trajectory(scene, actor, frames)
    actor[ENABLED] = 1.
    actor.update_tag()
    shape.update_tag()
    enabled_again = read_trajectory(scene, actor, frames)
    restored = [frame for i, frame in enumerate(frames) if np.array_equal(inactive[i], original[i])]
    reenabled = [frame for i, frame in enumerate(frames) if np.array_equal(enabled_again[i], initial_selected[i])]
    assert pin(Path(entry["edit_scope"]["path"])) == entry["edit_scope"]
    permission = json.loads(Path(entry["edit_scope"]["path"]).read_bytes())
    allowed = set(permission["sleeve_interior_vertices"])
    arm = set(np.unique(registry["arm_triangles"]))
    assert not arm & allowed
    summaries = []
    moving, protected_motion, zero_crossings, original_crossings, new_crossings, added_other = set(), [], [], [], [], []
    touched_clear, significant_clear, malformed_patch, exceeded = [], [], [], []
    near_hidden = {49, 49.34375, 49.65625, 50}
    for index, frame in enumerate(frames):
        new, old = initial_selected[index], original[index]
        assert digest_array(old) == archive["frame_rows"][index]["measured_world_sha256"]
        shift = new - old
        changed = np.flatnonzero(np.any(shift != 0., axis=1))
        moving.update(changed)
        before = archive["frame_rows"][index]
        after = before if not len(changed) else check_parts(new, registry)
        affected = np.flatnonzero(np.isin(tris, changed).any(axis=1)) if len(changed) else []
        other = contacts_delta(old, new, tris, affected) if len(affected) else None
        shape_check = patch_shape(old, new, tris, affected) if len(affected) else None
        outside = sorted(set(changed) - allowed)
        displacements = np.linalg.norm(shift[changed], axis=1) * 1000.
        peak = float(max(displacements)) if len(changed) else 0.
        total = float(sum(displacements))
        base_pairs = {(x["sleeve_triangle"], x["arm_triangle"]) for x in before["strict_crossing_pairs"]}
        trial_pairs = {(x["sleeve_triangle"], x["arm_triangle"]) for x in after["strict_crossing_pairs"]}
        if not base_pairs and len(changed):
            touched_clear.append(frame)
            if peak > 1000. * EPS_METRES:
                significant_clear.append(frame)
        if base_pairs:
            original_crossings.append(frame)
        if not trial_pairs:
            zero_crossings.append(frame)
        if trial_pairs - base_pairs:
            new_crossings.append(frame)
        if other and other["added_pairs"]:
            added_other.append(frame)
        if peak > permission["per_point_mm"] or total > permission["sum_mm"]:
            exceeded.append(frame)
        if (outside or len(changed) and (frame in near_hidden or frame not in dense)):
            protected_motion.append(frame)
        if shape_check and (shape_check["new_degenerate_faces"] or shape_check["flipped_tangent_faces"]):
            malformed_patch.append(frame)
        summaries.append({"frame": frame, "native_after_sha256": digest_array(new),
                          "origin_gap_mm": before["gap_mm"], "old_crossing_count": len(base_pairs),
                          "pose_before_classification": before["classification"],
                          "trial_face_contact": {key: after[key] for key in (
                              "classification", "gap_mm", "strict_crossing_pairs")},
                          "new_sleeve_arm_pairs": sorted(trial_pairs - base_pairs),
                          "changed": [{"vertex": int(vertex), "xyz_mm": (shift[vertex] * 1000).tolist(),
                                       "norm_mm": float(distance)}
                                      for vertex, distance in zip(changed, displacements, strict=True)],
                          "maximum_mm": peak, "aggregate_mm": total, "protected_vertices_changed": outside,
                          "crossings_in_other_nonincident_faces": other,
                          "incident_shape": shape_check,
                          "normal_signed_mm_range": signed_normal_range(old, tris, changed, shift)})
    choose = [i for i, frame in enumerate(frames) if frame in dense]
    kinematics = speeds(original[choose], initial_selected[choose], dense,
                        np.asarray(sorted(moving), dtype=np.int32), entry["fps"])
    uncertain = [row["frame"] for row in summaries
                 if row["trial_face_contact"]["classification"] == "near_zero_touch_or_ambiguous"]
    per_patch = [row for row in summaries if row["incident_shape"]]
    peak_shape = max(per_patch, default=None,
                     key=lambda row: abs((row["incident_shape"]["adjacent_normal_change_largest"] or {}).get("delta_deg", 0)))
    scope_ok = set(edited_key) <= allowed
    pass_guard = (not differences and scope_ok and len(restored) == len(frames) == len(reenabled)
                  and len(zero_crossings) == len(frames) and not new_crossings and not added_other
                  and not protected_motion and not malformed_patch and not exceeded and bool(moving))
    assert pin(asset) == input_pin
    save(output / "READBACK.json", {
        "status": ("tested_sample_guard_pass" if pass_guard else "tested_sample_guard_fail"),
        "supports_complete_temporal_repair": pass_guard and not significant_clear and not uncertain,
        "ordinary_writer_file": input_pin, "original_controlled_source": entry["blend"],
        "writer_layer": LAYER, "writer_enable_property": ENABLED, "actual_nonzero_key_deltas": edited_key.tolist(),
        "scope_ok": scope_ok, "native_source_structural_changes": differences, "total_frames": len(frames),
        "dense_frames": len(dense), "exact_off_frame_count": len(restored), "exact_restored_on_frame_count": len(reenabled),
        "disabled_mismatch_frames": sorted(set(frames) - set(restored)),
        "reenabled_mismatch_frames": sorted(set(frames) - set(reenabled)),
        "original_crossing_frames": original_crossings, "crossing_free_after_frames": len(zero_crossings),
        "new_sleeve_arm_crossing_frames": new_crossings, "new_nonneighbor_crossing_frames": added_other,
        "original_clear_changed_frames": touched_clear,
        "original_clear_change_above_oracle_resolution_frames": significant_clear,
        "protected_or_near_controls_changed_frames": protected_motion, "invalid_faces_frames": malformed_patch,
        "displacement_limits_exceeded_frames": exceeded, "unknown_touch_near_zero_frames": uncertain,
        "largest_shape_normal_change": peak_shape, "timed_native_motion": kinematics,
        "unknown_coverage": "Only the registered pair and changed-mesh nonincident candidates were measured. Contacts in other objects, exact time between samples, cloth thickness, and appearance approval stay open.",
        "pose_rows": summaries, "pid": os.getpid(), "wall_s": time.perf_counter() - started,
    })


def suite_arguments():
    manifest, output, *remaining = [Path(arg).resolve() for arg in sys.argv[sys.argv.index("--") + 1:]]
    entry = json.loads(manifest.read_bytes())["cases"]["midpose"]
    freeze = json.loads(PLAN.read_bytes())
    assert entry["blend"]["sha256"] == freeze["frozen_source_sha256"]
    output.mkdir(exist_ok=False)
    with np.load(entry["registration"]["path"], allow_pickle=False) as parts:
        registry = {key: parts[key] for key in parts.files}
    return entry, freeze, registry, output, remaining


if __name__ == "__main__":
    entry, freeze, registry, output, remaining = suite_arguments()
    if not remaining:
        source_pass(entry, freeze, registry, output)
    else:
        cold_score(entry, freeze, registry, output, *remaining)
