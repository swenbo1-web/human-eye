"""Bind a time-translated copy without providing private geometry answers to ordinary tools."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_pose_local_garment_repair_096" / "fixture"))
from stage096 import MIDPOSE_SHA, pin, save, pose_hash
from score096 import open_asset, set_frame, snapshot

SHIFT = 8.


def actions():
    for action in bpy.data.actions:
        for layer in action.layers:
            for strip in layer.strips:
                for slot in strip.channelbags:
                    for curve in slot.fcurves:
                        yield action, curve


def move_curve(curve):
    assert not len(curve.sampled_points) and not len(curve.modifiers)
    authored = [(tuple(point.co), tuple(point.handle_left), tuple(point.handle_right),
                 point.interpolation, point.handle_left_type, point.handle_right_type)
                for point in curve.keyframe_points]
    for point, (co, left, right, *settings) in zip(curve.keyframe_points, authored, strict=True):
        point.co = (co[0] + SHIFT, co[1])
        point.handle_left = (left[0] + SHIFT, left[1])
        point.handle_right = (right[0] + SHIFT, right[1])
    curve.update()
    error = 0.
    for point, (co, left, right, *settings) in zip(curve.keyframe_points, authored, strict=True):
        assert tuple(point.co) == (co[0] + SHIFT, co[1])
        assert (point.interpolation, point.handle_left_type, point.handle_right_type) == tuple(settings)
        error = max(error, abs(point.handle_left.x - left[0] - SHIFT),
                    abs(point.handle_right.x - right[0] - SHIFT),
                    abs(point.handle_left.y - left[1]), abs(point.handle_right.y - right[1]))
    return len(authored), error


def translate(source, old, target, registry):
    begin = time.perf_counter()
    scene, actor, _, _ = open_asset(source, old, registry)
    assert not any(item.animation_data and (item.animation_data.nla_tracks or item.animation_data.drivers)
                   for item in (*bpy.data.objects, *bpy.data.shape_keys, *bpy.data.scenes,
                                *bpy.data.armatures, *bpy.data.materials))
    assert not any(action.use_frame_range and not np.isfinite(action.frame_start) for action in bpy.data.actions)
    new_start, new_end = int(scene.frame_start + SHIFT), int(scene.frame_end + SHIFT)
    keys, fcurves, errors = 0, 0, []
    for _, curve in actions():
        points, error = move_curve(curve)
        keys += points
        fcurves += 1
        errors.append(error)
    for action in bpy.data.actions:
        if action.use_frame_range:
            action.frame_end += SHIFT
            action.frame_start += SHIFT
    scene.frame_end, scene.frame_start = new_end, new_start
    if scene.use_preview_range:
        scene.frame_preview_end += int(SHIFT)
        scene.frame_preview_start += int(SHIFT)
    set_frame(scene, old["initial_frame"] + SHIFT)
    assert bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True) == {"FINISHED"}
    return {"fcurves": fcurves, "keypoints": keys, "handle_max_absolute_translation_rounding": max(errors),
            "creation_wall_s": time.perf_counter() - begin}


def verify(source, current, before, after, registry, station):
    scene, actor, _, _ = open_asset(source, before, registry)
    start = time.perf_counter()
    base = {}
    signed = {}
    for frame in station:
        points = snapshot(scene, actor, frame)
        base[frame] = points
        current_eval = actor.evaluated_get(bpy.context.evaluated_depsgraph_get())
        signed[frame] = pose_hash(before, {actor.name: current_eval})
    scene, actor, _, _ = open_asset(current, after, registry)
    assert float(scene.frame_current_final) == after["initial_frame"]
    match_rows = []
    for frame in station:
        here = frame + SHIFT
        target = snapshot(scene, actor, here)
        current_eval = actor.evaluated_get(bpy.context.evaluated_depsgraph_get())
        after_sign = pose_hash(after, {actor.name: current_eval})
        exact = bool(np.array_equal(target, base[frame]))
        match_rows.append({"source_frame": frame, "translated_frame": here,
                           "exact_evaluated_world_vertices": exact,
                           "exact_local_plus_world_pose_hash": after_sign == signed[frame],
                           "pose_sha256": after_sign,
                           "max_coordinate_delta_m": float(np.max(np.abs(target - base[frame])))})
    assert all(x["exact_evaluated_world_vertices"] and x["exact_local_plus_world_pose_hash"] for x in match_rows)
    return match_rows, time.perf_counter() - start


def create(public, controls, root):
    source_doc = json.loads(public.read_bytes())
    original = source_doc["cases"]["midpose"]
    assert original["blend"]["sha256"] == MIDPOSE_SHA
    case_dir = root / "shifted"
    case_dir.mkdir(parents=True, exist_ok=False)
    target = case_dir / "INPUT.blend"
    old_source = Path(original["blend"]["path"])
    assert pin(old_source) == original["blend"]
    with np.load(original["registration"]["path"], allow_pickle=False) as data:
        registry = {k: data[k] for k in data.files}
    created = translate(old_source, original, target, registry)
    entry = deepcopy(original)
    entry["blend"] = pin(target)
    picture_set = dict(original["photos"])
    for key in ("near", "reverse_near"):
        picture_set.update(source_doc["cases"][key]["photos"])
    entry["schedule"] = [frame + SHIFT for frame in original["schedule"]]
    entry["photos"] = {}
    entry["initial_frame"] += SHIFT
    entry["replay_range"] = [x + SHIFT for x in original["replay_range"]]
    station = sorted({1., 25., 48., 51., 75., 101., *[49. + i / 64. for i in range(65)],
                      *map(float, picture_set.keys())})
    matching, cost = verify(old_source, target, original, entry, registry, station)
    sign = {x["source_frame"]: x["pose_sha256"] for x in matching}
    for frame, pictures in picture_set.items():
        for camera in pictures.values():
            assert camera["pose_sha256"] == sign[float(frame)]
            assert pin(Path(camera["path"])) == {k: camera[k] for k in ("path", "sha256", "bytes")}
        translated = float(frame) + SHIFT
        if translated in entry["schedule"]:
            entry["photos"][str(translated).removesuffix(".0")] = pictures
    entry["samples"] = list(entry["schedule"])
    permissions = json.loads(Path(entry["edit_scope"]["path"]).read_bytes())
    permissions["closed_edit_window"] = [49. + SHIFT, 50. + SHIFT]
    private_scope = root / "EDIT_SCOPE.json"
    save(private_scope, permissions)
    entry["edit_scope"] = pin(private_scope)
    initial_frame = entry["initial_frame"]
    near_cases = {}
    for src_case in ("near", "reverse_near"):
        photos_in = source_doc["cases"][src_case]["photos"]
        old_frame = source_doc["cases"][src_case]["initial_frame"]
        new_frame = old_frame + SHIFT
        # The positive held-out file stays untouched; cold primary activation is at its starting frame.
        # If a current-pose control is needed, register the ordinary interval and actual camera proof.
        near_cases[src_case] = {"frame": new_frame, "images": next(iter(photos_in.values()))}
    assert pin(target) == entry["blend"] and pin(old_source) == original["blend"]
    save(controls, {"source_registration": pin(public), "ordinary_source": entry["blend"],
                    "translated_frames_by": SHIFT, "physical_seconds_offset": SHIFT / entry["fps"],
                    "reason": "Nonzero integer translation inside matching source/copy binary32 time-magnitude bins",
                    "native_action_change": created, "evaluated_equivalence": matching,
                    "registered_photo_equivalence": list(entry["photos"]), "evaluation_s": cost,
                    "nonwriting_saved_initial_frame": initial_frame, "background_pid": os.getpid()})
    save(root / "PUBLIC.json", {"cases": {"shifted": entry}, "other_current_pose_observations": near_cases,
                               "public_scope": "same registered actual action, stage and camera, renamed time positions"})


if __name__ == "__main__":
    create(*[Path(x).resolve() for x in sys.argv[sys.argv.index("--") + 1:]])
