"""Own an explicitly authorized pose-local layer on a private Blender copy."""

import json
from math import floor
from time import perf_counter_ns

import bpy
import numpy as np

from . import posed_garment_contact_native as read
from . import posed_garment_repair_boundary_native as boundary_native
from . import posed_garment_repair_conditioned as conditioned
from . import posed_garment_repair_time as temporal
from . import posed_garment_repair_transition as transition
from .local_refine_native import guard_deadline, token
from .posed_garment_repair_skin import world_maps
from .posed_garment_repair_solve import solve


LAYER = "Human Eye Pose-local Sleeve Trial"
VERTEX_MM = 4.
TOTAL_MM = 8.


def _scope(config, subject, parts):
    spec = config["repair"]
    path = read._pinned(spec["edit_scope"])
    read.require(path.stat().st_size <= 128 * 1024, "repair_scope_file_too_large")
    with path.open(encoding="utf8") as stream:
        permitted = json.load(stream)
    vertices = permitted["sleeve_interior_vertices"]
    boundary = set(permitted["sleeve_boundary_vertices"])
    joins = set(permitted["sleeve_join_vertices"])
    count = len(subject.data.vertices)
    read.require(type(vertices) is list and 0 < len(vertices) <= 2000 and len(set(vertices)) == len(vertices)
                 and all(type(v) is int and 0 <= v < count for v in vertices)
                 and permitted["vertex_count"] == count
                 and permitted["closed_edit_window"] == spec["interval"]
                 and permitted["per_point_mm"] == VERTEX_MM and permitted["sum_mm"] == TOTAL_MM,
                 "repair_scope_invalid")
    owned_rows = set(map(int, parts["sleeve"]["rows"]))
    topology = read._mesh(subject.data)["triangles"]
    owned_vertices = set(map(int, topology[sorted(owned_rows)].ravel()))
    outside = [row for row in range(len(topology)) if row not in owned_rows]
    unrelated_vertices = set(map(int, topology[outside].ravel()))
    read.require(set(vertices) <= owned_vertices - unrelated_vertices - boundary - joins,
                 "repair_scope_overlaps_protected_surface")
    return sorted(vertices)


def _set_time(scene, frame):
    base = floor(frame)
    scene.frame_set(base, subframe=frame - base)
    bpy.context.view_layer.update()


def _sample(spec, scene, subjects, rig, parts, frame, writable=None):
    guard_deadline(spec)
    start = perf_counter_ns()
    _set_time(scene, frame)
    meshes, stamp, evaluated = read._pose(subjects, parts)
    read.require(abs(evaluated - frame) < 1e-6, "repair_evaluated_unexpected_time")
    report = read.inspect_pose(meshes, {role: parts[role]["rows"].tolist() for role in read.ROLES},
                              spec["posed_garment_contact"]["units_m"], lambda _stage: guard_deadline(spec))
    samples = {"frame": frame, "pose_sha256": stamp, "meshes": meshes, "inspection": report}
    method = spec["posed_garment_contact"]["repair"].get("method")
    if method == "certified_transition":
        read.require(evaluated == frame, "transition_native_frame_roundtrip_mismatch")
    if writable is not None and method in {"fixed_cloth_conditioned", "certified_transition"}:
        evaluated = subjects["sleeve"].evaluated_get(bpy.context.evaluated_depsgraph_get())
        materials = read.contact._rows(evaluated.data.polygons, "material_index", 1, np.int32)[:, 0]
        meshes["sleeve"]["materials"] = materials[meshes["sleeve"]["polygons"]]
    crossing_types = {"transverse_crossing"}
    if method == "certified_transition":
        crossing_types.add("numerically_marginal_intersection")
    if writable is not None and (report["pair_coverage"]["complete"] or method == "certified_transition"):
        corners = {v for w in report["witnesses"] if w["relation"] in crossing_types
                   for v in w["sleeve"]["vertices"]}
        if corners:
            samples["evaluated_world_from_native"] = world_maps(subjects["sleeve"], rig, corners & writable)
    samples["elapsed_ns"] = perf_counter_ns() - start
    return samples


def _timeline(spec, scene, subjects, rig, parts, writable, options):
    a, b = options["interval"]
    reserved = set(options["reserved_frames"])
    rows = {}

    def sample(frames):
        for frame in frames:
            if frame not in reserved and frame not in rows:
                rows[frame] = _sample(spec, scene, subjects, rig, parts, frame, writable)

    theory = options.get("method") in {"fixed_cloth_conditioned", "certified_transition"}
    divisions = conditioned.BASE_DIVISIONS if theory else 32
    passes = conditioned.TRANSITION_PASSES if theory else temporal.TRANSITION_REFINEMENT_PASSES
    probe = conditioned.transition_probes if theory else temporal.transition_probes
    sample(a + (b - a) * step / divisions for step in range(divisions + 1))
    for _ in range(passes):
        refined = probe([rows[f] for f in sorted(rows)])
        if not refined:
            break
        sample(refined)
    return [rows[f] for f in sorted(rows)]


def _summary(samples):
    result = []
    for row in samples:
        report = row["inspection"]
        result.append({"frame": row["frame"], "pose_sha256": row["pose_sha256"],
                       "crossing_pairs": report["crossing_pairs"], "boundary_touch_pairs": report["boundary_touch_pairs"],
                       "coplanar_overlap_pairs": report["coplanar_overlap_pairs"],
                       "complete": report["pair_coverage"]["complete"], "clearance": report["clearance"],
                       "reason": report["reason"], "elapsed_ns": row["elapsed_ns"]})
    return result


def _remove(subject, block):
    block.driver_remove("value")
    subject.shape_key_remove(block)
    bpy.context.view_layer.update()


def _add(subject, updates, knots, *, exact_subframes=False, scale=conditioned.FINE_DIVISIONS):
    keys = subject.data.shape_keys
    read.require(keys and keys.use_relative and keys.key_blocks.get(LAYER) is None and subject.data.users == 1
                 and not subject.show_only_shape_key and subject.mode == "OBJECT", "repair_editable_shape_layer_unavailable")
    basis = keys.reference_key
    block = subject.shape_key_add(name=LAYER, from_mix=False)
    try:
        block.relative_key = basis
        for vertex, delta in updates.items():
            block.data[vertex].co = tuple(a + b for a, b in zip(basis.data[vertex].co, delta))
        driver = block.driver_add("value")
        if exact_subframes:
            conditioned.author_curve(driver, knots, scale=scale)
            subject.data.update()
            return block
        driver.driver.type = "SCRIPTED"
        driver.driver.expression = "frame"
        for modifier in list(driver.modifiers):
            driver.modifiers.remove(modifier)
        driver.extrapolation = "CONSTANT"
        for data in temporal.bezier_points(knots):
            point = driver.keyframe_points.insert(*data["co"])
            point.interpolation = "BEZIER"
            point.handle_left_type = point.handle_right_type = "FREE"
            point.handle_left, point.handle_right = data["handle_left"], data["handle_right"]
        driver.update()
        subject.data.update()
    except BaseException:
        _remove(subject, block)
        raise
    return block


def _verify(spec, scene, subjects, rig, parts, block, samples, updates, knots, *, exact_subframes=False, finite=False):
    rows, moved_max, total_max = [], 0., 0.
    config = spec["posed_garment_contact"]
    units = config["units_m"] * 1000.
    writable = sorted(updates)
    arm_vertices = np.unique(parts["arm"]["triangles"])
    roles = {role: parts[role]["rows"].tolist() for role in read.ROLES} if finite else None
    evaluate = conditioned.weight_at if exact_subframes else temporal.weight_at
    for original in samples:
        frame = original["frame"]
        new = _sample(spec, scene, subjects, rig, parts, frame)
        expected = evaluate(knots, frame)
        before, after = original["meshes"]["sleeve"], new["meshes"]["sleeve"]
        value = block.value
        delta = after["points"] - before["points"]
        changed = np.flatnonzero(np.any(delta != 0., axis=1)).tolist()
        magnitudes = np.linalg.norm(delta[writable] @ before["matrix"][:3, :3].T, axis=1) * units
        maximum, total = float(max(magnitudes)), float(sum(magnitudes))
        moved_max, total_max = max(moved_max, maximum), max(total_max, total)
        observed, was = new["inspection"], original["inspection"]
        matrix = before["matrix"]
        spin = {}
        if exact_subframes:
            for label, mesh in (("before", before), ("after", after)):
                center, cell = transition.world_sample(mesh["points"][writable], matrix, config["units_m"])
                spin[f"{label}_m"] = center.tolist()
                if finite:
                    spin[f"{label}_cell_m"] = cell.tolist()
        if finite:
            relation = boundary_native.verify_relation(spec, original, new, roles, writable[0])
            spin["finite_relation"] = relation
            old_arm, new_arm = original["meshes"]["arm"], new["meshes"]["arm"]
            arm_fixed = (np.array_equal(old_arm["matrix"], new_arm["matrix"])
                         and np.array_equal(old_arm["points"][arm_vertices], new_arm["points"][arm_vertices]))
            contact_safe = relation["passes"] and arm_fixed
        else:
            contact_safe = (observed["status"] == "observed" and not observed["crossing_pairs"]
                            and observed["boundary_touch_pairs"] <= was["boundary_touch_pairs"]
                            and observed["coplanar_overlap_pairs"] <= was["coplanar_overlap_pairs"])
        rows.append({"frame": frame, "weight_expected": expected, "weight_readback": value, **spin,
                     "native_changed_vertices": changed, "vertex_max_mm": maximum, "sum_mm": total,
                     "crossing_pairs_before": was["crossing_pairs"], "crossing_pairs_after": observed["crossing_pairs"],
                     "touch_pairs_before": was["boundary_touch_pairs"], "touch_pairs_after": observed["boundary_touch_pairs"],
                     "pair_coverage_complete": observed["pair_coverage"]["complete"]})
        if (abs(value - expected) > 1e-5 or not np.array_equal(before["matrix"], after["matrix"])
                or set(changed) - set(writable) or not was["crossing_pairs"] and changed
                or maximum > VERTEX_MM or total > TOTAL_MM or not contact_safe):
            return {"status": "failed", "reason": "repair_readback_contact_time_dose_or_protection_failed", "samples": rows}
        if changed:
            affected = before["triangles"][np.any(np.isin(before["triangles"], changed), axis=1)]
            old, new = before["points"][affected], after["points"][affected]
            old_normal = np.cross(old[:, 1] - old[:, 0], old[:, 2] - old[:, 0])
            new_normal = np.cross(new[:, 1] - new[:, 0], new[:, 2] - new[:, 0])
            if np.any(np.einsum("ij,ij->i", old_normal, new_normal) <= 0.):
                return {"status": "failed", "reason": "repair_incident_face_flip", "samples": rows}
    return {"status": "observed", "vertex_max_mm": moved_max, "peak_sum_mm": total_max, "samples": rows}


def _motion(samples, fps):
    frames = np.array([row["frame"] for row in samples], dtype=np.float64)
    dt = np.diff(frames) / fps
    receipts = {}
    for label in ("before", "after"):
        points = np.array([row[f"{label}_m"] for row in samples], dtype=np.float64)
        displacements = np.diff(points, axis=0)
        speeds = displacements / dt[:, None, None]
        accelerations = np.diff(speeds, axis=0) / ((dt[1:] + dt[:-1]) * .5)[:, None, None]
        velocity_magnitudes = np.linalg.norm(speeds, axis=2)
        peak_at = int(np.unravel_index(np.argmax(velocity_magnitudes), velocity_magnitudes.shape)[0])
        receipts[label] = {"peak_speed_m_s": float(velocity_magnitudes.max()),
                           "peak_speed_interval_frames": frames[peak_at:peak_at + 2].tolist(),
                           "peak_step_mm": float(np.linalg.norm(displacements, axis=2).max()) * 1000.,
                           "peak_velocity_delta_m_s": float(np.linalg.norm(np.diff(speeds, axis=0), axis=2).max()),
                           "peak_acceleration_m_s2": float(np.linalg.norm(accelerations, axis=2).max())}
    return receipts


def dispatch_repair(spec, scene, subjects, rig, parts, current, observation, original):
    began = perf_counter_ns()
    config = spec["posed_garment_contact"]
    options = config["repair"]
    method = options.get("method")
    exact_subframes = method in {"fixed_cloth_conditioned", "certified_transition"}
    finite = method == "certified_transition"
    session = spec["session_id"]
    subject = subjects["sleeve"]
    plans = bpy.app.driver_namespace.setdefault("human_eye_posed_garment_trial_v1", {})
    plan = plans.get(session)
    op = spec["op"]
    if op == "prepare_garment_repair":
        read.require(not plan or not plan.get("active"), "revert_current_garment_trial_first")
        read.require(observation and observation["context"] == current
                     and observation["report"]["observation_ref"] == spec["observation_ref"],
                     "repair_observation_stale_or_unknown")
        samples = observation["report"]["samples"]
        exact = [row for row in samples if row["status"] == "observed" and row["crossing_pairs"]]
        if not exact:
            return {"status": "unchanged", "reason": "no_certified_crossing_in_observation", "writes": 0}
        read.require(observation["report"]["coverage"]["requested_range"] == options["interval"],
                     "repair_requires_registered_full_interval")
        scope = _scope(config, subject, parts)
        possible = {v for row in exact for witness in row["witnesses"] if witness["relation"] == "transverse_crossing"
                    for v in witness["sleeve"]["vertices"]}
        read.require(possible.intersection(scope), "no_crossing_in_released_sleeve_interior")
        ref = token("garment-plan")
        plans[session] = {"ref": ref, "context": current, "scope": scope, "used": False}
        return {"status": "garment_trial_authorization_required", "writes": 0,
                "plan_ref": ref, "licensed_native_vertices": scope, "crossing_vertices_within_license": sorted(possible.intersection(scope)),
                "interval": options["interval"], "vertex_max_mm": VERTEX_MM, "sum_max_mm": TOTAL_MM,
                "protected": ["sleeve_root", "cuff", "bare_arm", "outside_released_interior", "frames_outside_repair_interval"],
                "next_request": {"op": "preview_garment_repair", "session_id": session, "plan_ref": ref, "authorize": True},
                "native_wall_ns": perf_counter_ns() - began}

    if op == "revert_garment_repair":
        read.require(plan and plan.get("active") == spec["preview_ref"] and plan.get("preview_context") == current,
                     "repair_preview_stale_or_unknown")
        block = subject.data.shape_keys.key_blocks.get(LAYER)
        read.require(block, "repair_preview_driver_missing")
        _remove(subject, block)
        read.require(read._scene_stamp(scene, subjects, rig, parts) == plan["context"], "repair_reversion_unverified")
        plans.pop(session)
        return {"status": "garment_trial_reverted", "exact_restoration_verified": True,
                "saved": False, "native_wall_ns": perf_counter_ns() - began}

    read.require(op == "preview_garment_repair" and spec["authorize"] is True and plan and plan["ref"] == spec["plan_ref"]
                 and not plan["used"] and plan["context"] == current, "repair_plan_stale_or_already_used")
    plan["used"] = True
    initial = (scene.frame_current, scene.frame_subframe)
    block = None
    retained = False
    phase = "sample_baseline"
    report = {"status": "garment_trial_refused", "layer_created_temporarily": False, "saved": False}
    try:
        rows = _timeline(spec, scene, subjects, rig, parts, set(plan["scope"]), options)
        report["baseline_samples"] = _summary(rows)
        phase = "prove_temporal_support"
        support = temporal.support(rows)
        report["temporal_support"] = support
        read.require(support["status"] == "ready" and not any(temporal.weight_at(support["knots"], f)
                     for f in options["reserved_frames"]), support.get("reason", "repair_reserved_pose_not_fixed"))
        phase = "fit_native_displacement"
        proposed = solve(rows, parts["sleeve"]["rows"], plan["scope"], config["units_m"],
                         lambda _stage: guard_deadline(spec), fixed_cloth_anchors=exact_subframes)
        report["proposal"] = proposed
        read.require(proposed["status"] == "ready", proposed.get("reason", "repair_displacement_unavailable"))
        scale = conditioned.FINE_DIVISIONS
        bracket = None
        if finite:
            phase = "resolve_finite_contact_and_dose"
            def sample(frame):
                return _sample(spec, scene, subjects, rig, parts, frame, set(plan["scope"]))

            roles = {role: parts[role]["rows"].tolist() for role in read.ROLES}
            rows, knots, bracket = boundary_native.acquire(spec, rows, sample, roles, proposed, report)
            scale = transition.curve_scale(knots)
        elif exact_subframes:
            phase = "condition_dose_on_actual_crossings"
            knots = conditioned.profile(rows, proposed["frame_weight_bounds"], options["reserved_frames"])
        else:
            knots = support["knots"]
        if exact_subframes:
            report["conditioned_knots"] = knots
        phase = "verify_original_before_preview"
        _set_time(scene, sum(initial))
        read.require(read._scene_stamp(scene, subjects, rig, parts) == current, "repair_baseline_changed_before_preview")
        guard_deadline(spec)
        phase = "create_preview_layer"
        block = _add(subject, proposed["displacements"], knots, exact_subframes=exact_subframes, scale=scale)
        report["layer_created_temporarily"] = True
        if exact_subframes:
            driver = next(row for row in subject.data.shape_keys.animation_data.drivers
                          if row.data_path == block.path_from_id("value"))
            report["native_driver"] = conditioned.verify_curve(driver, knots, scale=scale)
        phase = "verify_preview_samples"
        validation = _verify(spec, scene, subjects, rig, parts, block, rows, proposed["displacements"], knots,
                             exact_subframes=exact_subframes, finite=finite)
        report["preview_readback"] = validation
        read.require(validation["status"] == "observed", validation.get("reason", "repair_preview_unverified"))
        if exact_subframes:
            report["producer_motion"] = _motion(validation["samples"], config["fps"])
        if finite:
            phase = "verify_native_transition_motion"
            motion = transition.native_motion(validation["samples"], bracket, config["fps"])
            report["native_transition_motion"] = motion
            read.require(not any(row["observable_speed_increase"] for row in motion.values()),
                         "transition_observable_native_speed_increase")
        guard_deadline(spec)
        _set_time(scene, sum(initial))
        active = token("garment-preview")
        plan.update(active=active, preview_context=read._scene_stamp(scene, subjects, rig, parts))
        retained = True
        report.update(status="garment_trial_previewed", preview_ref=active,
                      next_request={"op": "revert_garment_repair", "session_id": session, "preview_ref": active},
                      independent_samples_and_appearance_unverified=True)
    except (OSError, ValueError) as exc:
        report.update(reason=str(exc), stopped_phase=phase)
    finally:
        if block is not None and not retained:
            _remove(subject, block)
        scene.frame_set(initial[0], subframe=initial[1])
        bpy.context.view_layer.update()
        if not retained:
            read.require(read._scene_stamp(scene, subjects, rig, parts) == current,
                         "repair_original_live_state_unverified")
            report["exact_restoration_verified"] = True
        read.require(read.native.file_hash(original) == spec["expected_input_sha256"], "repair_source_file_changed")
    report["native_wall_ns"] = perf_counter_ns() - began
    return report
