"""Test a read-only neighbourhood as fit input and check actual native motion on a denser time grid."""
from bisect import bisect_left
from collections import defaultdict
import json
from pathlib import Path
import sys
from unittest.mock import patch

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_pose_local_garment_repair_096_review"))
from trace_fit import evaluated, contacts, frozen_plugin, frozen_samples, digest
sys.path.insert(0, str(HERE.parent / "m6_pose_local_garment_repair_096"))
from qualify import other_crossings


def proposal(samples, roles, writable, units, fit):
    old_anchors = fit._anchors
    rings = {}

    def fixed_neighbours(adjacency, vertex, crossed):
        anchors = old_anchors(adjacency, vertex, crossed)
        if len(anchors) < 3:
            # These vertices belong to the registered sleeve and cannot receive this stroke.
            anchors = sorted(adjacency[vertex] - writable)
        rings[vertex] = anchors
        return anchors

    with patch.object(fit, "_anchors", fixed_neighbours):
        plan = fit.solve(samples, roles["sleeve"], writable, units)
    if plan["status"] != "ready":
        raise ValueError(plan["reason"])
    vertex, = plan["displacements"]
    anchors = rings[vertex]
    assert len(anchors) > 3 and not (set(anchors) & writable)
    return vertex, anchors, plan


def dose_observations(samples, vertex, anchors, direction, units, fit):
    clear = [s for s in samples if fit._verified_clear(s)]
    times = [s["frame"] for s in clear]
    mm = units * 1000
    knots, held_errors = [], []
    for sample in samples:
        frame = sample["frame"]
        if not sample["inspection"]["crossing_pairs"]:
            knots.append((frame, 0.))
            continue
        index = bisect_left(times, frame)
        refs = (clear[index-1], clear[index])
        projected = fit._rest_map(sample, vertex) @ direction * mm
        needed = []
        for w in sample["inspection"]["witnesses"]:
            if w["relation"] != "transverse_crossing":
                continue
            p = fit._pair_plane(sample, refs, w, mm)
            distance = p.signed_mm[p.corners.index(vertex)]
            outward = p.outward @ projected
            assert outward > 0 and distance < 0
            needed.append((.005-distance)/outward)
        level = max(needed)
        assert 0 < level <= 1.0000000001
        knots.append((frame, float(min(level, 1.))))
        for ref in refs:
            old = fit._world(ref, "sleeve", anchors, mm)
            now = fit._world(sample, "sleeve", anchors, mm)
            for i in range(len(anchors)):
                keep = [a for j, a in enumerate(anchors) if j != i]
                residual, _ = fit._transported_delta(sample, ref, anchors[i], keep, mm)
                held_errors.append(float(np.linalg.norm(residual)))
            assert np.linalg.matrix_rank(old-old.mean(0), tol=.01) >= 2
            assert np.linalg.matrix_rank(now-now.mean(0), tol=.01) >= 2
    return knots, max(held_errors)


def driver_curve(block):
    curve, = [f for f in block.id_data.animation_data.drivers if f.data_path == block.path_from_id("value")]
    return curve


def set_knots(block, knots, smooth, scale_times=False):
    # Shape-preserving Hermite interpolation (weighted harmonic mean at internal knots).
    curve = driver_curve(block)
    curve.keyframe_points.clear()
    curve.keyframe_points.add(len(knots))
    if scale_times:
        first = knots[0][0]
        shortest = min(b[0]-a[0] for a,b in zip(knots,knots[1:]))
        scale = 2.**max(0.,float(np.ceil(-np.log2(shortest))))
        curve.driver.expression = f"(frame-{first})*{scale}"
        knots = [((frame-first)*scale, weight) for frame,weight in knots]
    times, weights = np.asarray(knots).T
    h = np.diff(times)
    secants = np.diff(weights)/h
    slopes = np.zeros(len(times))
    for i, (left,right) in enumerate(zip(secants, secants[1:]), 1):
        if smooth and left*right > 0:
            a, b = 2*h[i]+h[i-1], h[i]+2*h[i-1]
            slopes[i] = (a+b)/(a/left+b/right)
    for i, point in enumerate(curve.keyframe_points):
        x, y = knots[i]
        point.co = (x,y)
        point.interpolation = "BEZIER"
        point.handle_left_type = point.handle_right_type = "FREE"
        dx_left = (x-times[max(0,i-1)])/3
        dx_right = (times[min(i+1,len(times)-1)]-x)/3
        point.handle_left = (x-dx_left, y-slopes[i]*dx_left)
        point.handle_right = (x+dx_right, y+slopes[i]*dx_right)
    curve.update()
    if scale_times:
        assert len(curve.keyframe_points) == len(knots)
        assert all(abs(curve.evaluate(x)-y) < 1e-5 for x,y in knots)


def bend(points, faces, linked):
    corners = points[faces]
    normals = np.cross(corners[:,1]-corners[:,0], corners[:,2]-corners[:,0])
    normals /= np.linalg.norm(normals, axis=1)[:,None]
    angles = [np.rad2deg(np.arccos(np.clip(normals[i] @ normals[j], -1, 1))) for i,j in linked]
    return normals, np.asarray(angles)


def kinematics(trajectory, fps, steps):
    data = np.asarray(trajectory)
    speed = np.diff(data,axis=0)*fps*steps
    acceleration = np.diff(speed,axis=0)*fps*steps
    return dict(max_speed_mm_s=float(np.linalg.norm(speed,axis=1).max()),
                max_discrete_acceleration_mm_s2=float(np.linalg.norm(acceleration,axis=1).max()))


def score(scene, cloth, block, roles, vertex, start, end, sample_times, steps=256):
    assert end-start == 1
    fps = scene.render.fps/scene.render.fps_base
    before_xyz, after_xyz, offsets = [], [], []
    counts = defaultdict(int)
    limits = defaultdict(float)
    gaps = []
    observed_failures = []
    changed_clear = []
    peak_record = None
    faces = linked = None
    for n in range(steps+1):
        frame = start+n/steps
        block.mute = True
        old, tri = evaluated(scene,cloth,frame)
        block.mute = False
        new, trial_tri = evaluated(scene,cloth,frame)
        assert np.array_equal(tri,trial_tri)
        if faces is None:
            faces = tri[np.any(tri==vertex,axis=1)]
            linked = [(i,j) for i in range(len(faces)) for j in range(i) if len(set(faces[i]) & set(faces[j])) == 2]
        changed = np.flatnonzero(np.any(new!=old,axis=1))
        assert set(changed.tolist()) <= {vertex}
        baseline, g0 = contacts(old,tri,roles["sleeve"],roles["arm"])
        if len(changed):
            current,gap = contacts(new,tri,roles["sleeve"],roles["arm"])
            new_pairs = other_crossings(new,tri,vertex)-other_crossings(old,tri,vertex)
            counts["new_other_pair_observations"] += len(new_pairs)
        else:
            current,gap = baseline,g0
        n0,b0 = bend(old,faces,linked)
        n1,b1 = bend(new,faces,linked)
        counts["incident_face_reversals"] += int(np.sum((n0*n1).sum(1)<=0))
        limits["max_incident_bend_change_deg"] = max(limits["max_incident_bend_change_deg"],float(np.max(np.abs(b1-b0))))
        delta = (new[vertex]-old[vertex])*1000
        displacement = float(np.linalg.norm(delta))
        if baseline:
            counts["baseline_crossing_poses"] += 1
        if current:
            observed_failures.append(frame)
        else:
            gaps.append(gap)
        if not baseline and len(changed):
            changed_clear.append([frame,displacement])
        if frame in sample_times:
            counts["fit_poses"] += 1
            counts["fit_poses_with_remaining_crossing"] += bool(current)
        if n == steps//2:
            peak_record = dict(frame=frame, crossing_before=len(baseline), crossing_after=len(current), gap_mm=gap, displacement_mm=displacement)
        limits["peak_displacement_mm"] = max(limits["peak_displacement_mm"],displacement)
        before_xyz.append(old[vertex]*1000)
        after_xyz.append(new[vertex]*1000)
        offsets.append(delta)
    exterior = []
    for f in (1,25,48,51,75,101):
        block.mute = True
        before,_ = evaluated(scene,cloth,f)
        block.mute = False
        after,_ = evaluated(scene,cloth,f)
        diff=np.flatnonzero(np.any(before!=after,axis=1))
        assert set(diff.tolist()) <= {vertex}
        exterior.append(dict(frame=f, changed_vertices=len(diff), displacement_mm=float(np.linalg.norm(before[vertex]-after[vertex])*1000)))
    return dict(steps=steps, fps=fps, samples=steps+1, counts=dict(counts), limits=dict(limits),
                peak=peak_record, min_separated_gap_mm=min(gaps), remaining_crossing_frames=observed_failures,
                previously_clear_frames_moved=changed_clear, non_target_coordinates_bitwise=True, outside_checks=exterior,
                original_motion=kinematics(before_xyz,fps,steps), resulting_motion=kinematics(after_xyz,fps,steps),
                correction_motion=kinematics(offsets,fps,steps))


def run():
    from human_eye_plugin import posed_garment_repair_native as native
    from human_eye_plugin import posed_garment_repair_solve as fit
    from human_eye_plugin import posed_garment_repair_time as timing
    spec, scene, objects, roles, writable, samples, refusal = frozen_samples()
    vertex, anchors, plan = proposal(samples, roles, writable, spec["units_m"], fit)
    shifts = plan["displacements"]
    measured, held = dose_observations(samples, vertex, anchors, np.asarray(shifts[vertex]), spec["units_m"], fit)
    plateau = timing.support(samples)["knots"]
    records = {}
    scaled = "--scaled" in sys.argv
    controls = (("scaled_plateau",plateau),("scaled_weights_from_crossings",measured)) if scaled else (
        ("old_plateau",plateau),("exact_knots_plateau",plateau),("weights_from_local_crossings",measured))
    for name, knots in controls:
        cloth = objects["sleeve"]
        block = native._add(cloth,shifts,knots)
        try:
            if name != "old_plateau":
                set_knots(block,knots,smooth=name.endswith("crossings"),scale_times=scaled)
            records[name] = score(scene,cloth,block,roles,vertex,samples[0]["frame"],samples[-1]["frame"],set(s["frame"] for s in samples))
            records[name]["authored_knots"] = knots
            records[name]["actual_knots"] = [list(p.co) for p in driver_curve(block).keyframe_points]
            records[name]["driver_expression"] = driver_curve(block).driver.expression
        finally:
            native._remove(cloth,block)
    assert digest(spec["blend"]["path"]) == spec["blend"]["sha256"]
    return dict(source_sha256=spec["blend"]["sha256"], original_ordinary_refusal=refusal, licensed_count=len(writable),
                vertex=vertex, fixed_anchors=anchors, max_leave_one_out_error_mm=held, measured_weights=measured,
                same_peak_native_delta=shifts[vertex], trajectories=records,
                scope="Counterfactual fit in an isolated Blender process. All evaluations use the native rig. A finite time grid on one controlled animation; no production preview or delivery.")


if __name__ == "__main__":
    with frozen_plugin():
        result = run()
    output = "CONDITIONED_TIME.json" if "--scaled" in sys.argv else "PREFLIGHT.json"
    (HERE / output).write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
