"""Freeze and independently reopen the 037 profiles with all native scene surfaces."""
from __future__ import annotations

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns, process_time_ns

import numpy as np


RUNS = Path("D:/HumanEye/runs")
WIND = RUNS / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1"
WIND_CONFIG = RUNS / "M6-PLUGIN-REFINE-REMAINING-REACH-036/secondary/ordinary_001/fengchi/LIVE_EDITABLE.json"
FACE = RUNS / "M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/candidate_001/face_open"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
PLANNING_COMMIT = "697dd8958"
SOURCE_RAY_POSITION_MM = .002
LIMITS = {"position_uncertainty_mm": SOURCE_RAY_POSITION_MM, "depth_uncertainty_mm": .004,
          "comparison_uncertainty_mm": .008, "material_drift_limit_mm": .02}


def load(path):
    return json.loads(Path(path).read_bytes())


def write(path, obj):
    with Path(path).open("x", encoding="utf-8") as out:
        json.dump(obj, out, ensure_ascii=False, indent=2)
        out.write("\n")


def receipt(path, expected=None):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as source:
        fingerprint = file_digest(source, "sha256").hexdigest()
    if expected is not None and fingerprint != expected:
        raise ValueError(f"archive identity changed: {path}")
    return {"path": str(path), "sha256": fingerprint, "bytes": path.stat().st_size}


def registered_case(config_path, case, front_up, front_origin_component):
    data = load(config_path)["local_refine"]
    proof = data["registration"]
    front = data["visual"]["views"]["front"]
    z = np.asarray(front["back"], dtype=float)
    z /= np.linalg.norm(z)
    y = np.asarray(front.get("up", front_up), dtype=float)
    y -= z * np.dot(z, y)
    y /= np.linalg.norm(y)
    x = np.cross(y, z)
    x /= np.linalg.norm(x)
    assert np.array_equal(z, proof["view_direction_outward"])
    assert np.count_nonzero(np.stack((x, y, z))) == 3
    return {"case": case, "registration": proof, "front_camera": front, "front_up_default": front_up,
            "right": x.tolist(), "up": y.tolist(), "outward": z.tolist(),
            "ray_front_coordinate": front_origin_component, "ray_range_world": proof["visibility_ray"]["max_distance_world"],
            "source_config": receipt(config_path), "limits": LIMITS,
            "scales": [{"label": "quarter", "radius_fraction": .25}, {"label": "half", "radius_fraction": .5}]}


def freeze(output):
    output.mkdir(exist_ok=False)
    wind = registered_case(WIND_CONFIG, "wind", [0, 0, 1], 2.509999989388928)
    assert wind["right"] == [0, 1, 0] and wind["up"] == [0, 0, 1]
    wind["stages"] = {}
    for state in ("before", "light", "subtle"):
        stage = WIND / "fixture/independent_visual_002" / state
        prior = load(stage / "NATIVE_REOPEN.json")
        wind["stages"][state] = {
            "blend": receipt(prior["input"]["path"], prior["input"]["sha256"]),
            "archived_blender_read": receipt(stage / "NATIVE_REOPEN.json"),
            "archived_point_arrays": receipt(stage / "EVALUATED.npz")}
    face = registered_case(FACE / "LIVE_CENTER_TRANSITION_032.json", "face", [0, 1, 0], .7642650928344176)
    assert face["right"] == [1, 0, 0] and face["up"] == [0, 1, 0]
    cfg = load(FACE / "LIVE_CENTER_TRANSITION_032.json")["local_refine"]
    saved = load(FACE / "PRODUCT_REOPEN.json")
    assert saved["verified"] and saved["saved_file_unchanged"]
    face["stages"] = {
        "before": {"blend": receipt(cfg["input_blend"], cfg["input_sha256"]),
                   "archived_point_arrays": receipt(FACE / "ORIGINAL_NATIVE_ARRAYS.npz")},
        "trial": {"blend": receipt(saved["save_receipt"]["path"], saved["saved_file"]["sha256"]),
                  "archived_blender_read": receipt(saved["verification"]["readback_record"]),
                  "archived_point_arrays": receipt(FACE / "ACTUAL_TRIAL_ARRAYS.npz")}}
    write(output / "CANDIDATE_INPUTS.json", {
        "frozen_planning_commit": PLANNING_COMMIT, "read_only": True,
        "references_available_to_candidate": False,
        "settings": {"front_axis": "orthographic_screen_right_and_up", "positive": "skin_outward",
                     "heights": "relative_to_each_drafts_own_endpoints", "thresholds_mm": LIMITS},
        "cases": {"wind": wind, "face": face}})
    reference = cfg["measurement"]["reference"]
    ref = load(reference["path"])
    write(output / "PRIVATE_SCORING_INPUTS.json", {
        "candidate_access": "none", "purpose": "independent Face sign and natural profile control only",
        "case": "face", "stage": "held_out_healthy",
        "registered_object": ref["object_name"],
        "blend": receipt(reference["source_blend"], ref["source_blend_sha256"]),
        "points": receipt(reference["path"], reference["sha256"])})


def _rows(collection, field, width, dtype):
    values = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(field, values)
    return values if width == 1 else values.reshape(len(collection), width)


def _mesh_data(mesh, matrix):
    mesh.calc_loop_triangles()
    local = _rows(mesh.vertices, "co", 3, np.float32)
    triangles = _rows(mesh.loop_triangles, "vertices", 3, np.int32)
    polygons = _rows(mesh.loop_triangles, "polygon_index", 1, np.int32)
    slots = _rows(mesh.polygons, "material_index", 1, np.int32)
    return {"local": local, "world": local.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3],
            "triangles": triangles, "polygons": polygons,
            "triangle_loops": _rows(mesh.loop_triangles, "loops", 3, np.int32),
            "material_slots": slots[polygons], "matrix": matrix}


def blender_snapshot(job_path, leaf):
    import bpy

    started, cpu = perf_counter_ns(), process_time_ns()
    job = load(job_path)
    source, proof = job["source"], job["registration"]
    blend = Path(bpy.data.filepath).resolve()
    assert blend == Path(source["path"]) and receipt(blend) == source
    scene = bpy.context.scene
    view_layer = bpy.context.view_layer
    target = scene.objects[proof["object_name"]]
    mode = target.mode
    if mode != "OBJECT":
        view_layer.objects.active = target
        bpy.ops.object.mode_set(mode="OBJECT")
    assert target.mode == "OBJECT" and target.type == "MESH" and target.visible_get(view_layer=view_layer)
    assert [scene.frame_current, scene.frame_subframe] == proof["frame"]
    assert scene.unit_settings.scale_length == proof["units_m"]
    assert not target.modifiers and target.library is None and target.data.library is None
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    base = _mesh_data(target.data, np.asarray(target.matrix_world, dtype=np.float64))
    evaluated = target.evaluated_get(graph)
    subject = _mesh_data(evaluated.data, np.asarray(evaluated.matrix_world, dtype=np.float64))
    for name in ("triangles", "polygons", "triangle_loops", "material_slots", "matrix"):
        assert np.array_equal(base[name], subject[name])
    face = proof["source_triangle"]
    assert subject["triangles"][face].tolist() == proof["source_vertices"]
    assert subject["triangle_loops"][face].tolist() == proof["source_corner_loops"]
    assert subject["polygons"][face].item() == proof["source_polygon"]
    base_objects = list(scene.objects)
    records, surface_index, convert_errors = [], {}, []
    subject_seen = 0
    arrays = dict(subject)
    arrays["native_base"] = base["local"]
    object_types_with_surface = {"MESH", "CURVE", "CURVES", "SURFACE", "META", "FONT", "POINTCLOUD",
                                 "VOLUME", "GREASEPENCIL", "GPENCIL", "HAIR"}
    for instance in graph.object_instances:
        obj = instance.object
        original = obj.original
        name = original.name_full
        if not instance.is_instance and not instance.show_self:
            records.append({"source": name, "object_type": obj.type, "observed": "hidden_show_self"})
            continue
        if not instance.is_instance and original not in base_objects:
            convert_errors.append({"source": name, "why": "evaluated_visibility_unaccounted"})
            continue
        if not instance.is_instance and not original.visible_get(view_layer=view_layer):
            records.append({"source": name, "object_type": obj.type, "observed": "not_in_visible_view_layer"})
            continue
        matrix = np.asarray(instance.matrix_world, dtype=np.float64)
        if not instance.is_instance and original == target:
            subject_seen += 1
            assert np.array_equal(subject["matrix"], matrix)
            identity = "registered_subject"
        elif obj.type in {"MESH", "CURVE", "SURFACE", "META", "FONT"}:
            instance_id = ":".join(str(int(i)) for i in instance.persistent_id) if instance.is_instance else ""
            identity = "occluder_" + str(len(surface_index))
            mesh = obj.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
            try:
                if mesh is None:
                    raise ValueError("evaluated surface is not available")
                portion = _mesh_data(mesh, matrix)
                for field, value in portion.items():
                    arrays[f"{identity}__{field}"] = value
                surface_index[identity] = {"source": name, "persistent_instance_id": instance_id,
                                           "triangle_count": len(portion["triangles"])}
            except (ValueError, RuntimeError) as err:
                convert_errors.append({"source": name, "why": str(err)})
            finally:
                if mesh is not None:
                    obj.to_mesh_clear()
        elif obj.type in object_types_with_surface:
            identity = "cannot_confirm_evaluated_surface"
            convert_errors.append({"source": name, "why": identity})
        else:
            identity = "non_surface"
        records.append({"source": name, "object_type": obj.type, "observed": identity,
                        "instance": bool(instance.is_instance), "matrix": matrix.tolist()})
    assert subject_seen == 1
    keys = target.data.shape_keys
    key_blocks = []
    for index, key in enumerate(keys.key_blocks if keys else ()):
        coords = _rows(key.data, "co", 3, np.float32)
        key_blocks.append({"name": key.name, "value": key.value, "mute": key.mute, "relative": key.relative_key.name,
                           "group": key.vertex_group, "coords_sha256": sha256(coords.tobytes()).hexdigest(),
                           "value_editable": not key.is_property_readonly("value")})
        arrays[f"shape_key_{index}"] = coords
    material_binding = [slot.material.name_full if slot.material else None for slot in evaluated.material_slots]
    array_path = leaf / "NATIVE.npz"
    np.savez_compressed(array_path, **arrays)
    write(leaf / "NATIVE.json", {
        "status": "captured" if not convert_errors else "visibility_unknown",
        "source": source, "stage": job["stage"], "pid": os.getpid(), "blender": bpy.app.version_string,
        "scene": scene.name, "view_layer": view_layer.name, "object": target.name_full, "mesh": target.data.name_full,
        "mode_open": mode, "mode_used_for_evaluated_read": target.mode, "frame": proof["frame"],
        "units_m": scene.unit_settings.scale_length, "registered_triangle": face, "registered_polygon": proof["source_polygon"],
        "material_binding": material_binding, "registered_material_slot": subject["material_slots"][face].item(),
        "observed_scene_objects": records, "occluder_arrays": surface_index, "uncaptured_surface_reasons": convert_errors,
        "active_shape_key_index": target.active_shape_key_index,
        "shape_keys_relative": keys.use_relative if keys else None, "shape_keys": key_blocks,
        "array_file": receipt(array_path), "wall_ns": perf_counter_ns() - started, "cpu_ns": process_time_ns() - cpu})


def load_snapshot(leaf):
    leaf = Path(leaf)
    record = load(leaf / "NATIVE.json")
    receipt(leaf / "NATIVE.npz", record["array_file"]["sha256"])
    if record["status"] != "captured":
        raise ValueError("whole scene visibility incomplete")
    fields = ("world", "triangles", "material_slots", "polygons", "triangle_loops", "matrix")
    with np.load(leaf / "NATIVE.npz", allow_pickle=False) as arrays:
        return {"subject": {name: arrays[name] for name in fields},
                "occluders": {info["source"] + "#" + info["persistent_instance_id"]:
                              {name: arrays[f"{entry}__{name}"] for name in fields}
                              for entry, info in record["occluder_arrays"].items()}}


def _run_blender(executable, job, leaf, timeout, *, worker=None, required_result="NATIVE.json"):
    profile = leaf / "profile"
    profile.mkdir()
    environment = os.environ.copy()
    for key in ("BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_DATAFILES", "BLENDER_USER_EXTENSIONS",
                "LOCALAPPDATA", "APPDATA", "TMP", "TEMP"):
        isolated = profile / key
        isolated.mkdir()
        environment[key] = str(isolated)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    script = Path(__file__ if worker is None else worker).resolve()
    command = [str(executable), "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
               job["source"]["path"], "--python-exit-code", "3", "--python", str(script),
               "--", str(leaf / "JOB.json"), str(leaf)]
    write(leaf / "JOB.json", job)
    write(leaf / "COMMAND.json", command)
    began = perf_counter_ns()
    with (leaf / "stdout.log").open("xb") as out, (leaf / "stderr.log").open("xb") as err:
        process = subprocess.Popen(command, cwd=profile, env=environment, stdout=out, stderr=err,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        timed_out = False
        try:
            status = process.wait(timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            status = process.wait(timeout=10)
    unchanged = receipt(job["source"]["path"]) == job["source"]
    result = {"pid": process.pid, "exit_code": status, "completed": not timed_out,
              "wall_ns": perf_counter_ns() - began, "source_unchanged": unchanged,
              "native_read": (leaf / required_result).is_file()}
    write(leaf / "CLOSED.json", result)
    if status or timed_out or not unchanged or not result["native_read"]:
        raise RuntimeError(f"isolated Blender read failed: {leaf}")
    assert load(leaf / required_result)["pid"] == process.pid
    return result


def capture(frozen, output, executable, timeout, case, states):
    cfg = load(frozen / "CANDIDATE_INPUTS.json")["cases"][case]
    executable = executable.resolve(strict=True)
    stages = dict(cfg["stages"])
    if case == "face" and "held_out_healthy" in states:
        private = load(frozen / "PRIVATE_SCORING_INPUTS.json")
        stages[private["stage"]] = {"blend": private["blend"]}
    output.mkdir(parents=True, exist_ok=False)
    confirmed = {}
    for state in states:
        leaf = output / state
        leaf.mkdir()
        job = {"source": stages[state]["blend"], "registration": cfg["registration"], "stage": state}
        confirmed[state] = _run_blender(executable, job, leaf, timeout)
        archived = stages[state].get("archived_point_arrays")
        if archived:
            receipt(archived["path"], archived["sha256"])
            with np.load(archived["path"], allow_pickle=False) as old, np.load(leaf / "NATIVE.npz", allow_pickle=False) as new:
                mapping = ({"points": "local", "native_triangles": "triangles", "native_polygons": "polygons",
                            "triangle_loops": "triangle_loops", "triangle_material_slots": "material_slots",
                            "matrix_world": "matrix"} if case == "wind" else
                           {"evaluated": "local", "source": "native_base", "triangles": "triangles",
                            "polygons": "polygons", "loops": "triangle_loops", "matrix": "matrix", "world": "world"})
                assert all(np.array_equal(old[k], new[v]) for k, v in mapping.items())
                confirmed[state]["all_native_arrays_equal_to_prior_independent_record"] = True
    write(output / "CAPTURE.json", {"case": case, "stages": confirmed, "blender": receipt(executable)})


def main():
    if "--" in sys.argv:
        job, leaf = map(Path, sys.argv[sys.argv.index("--") + 1:])
        blender_snapshot(job, leaf)
        return
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="cmd", required=True)
    fixed = commands.add_parser("freeze")
    fixed.add_argument("output", type=Path)
    scan = commands.add_parser("capture")
    scan.add_argument("frozen", type=Path)
    scan.add_argument("output", type=Path)
    scan.add_argument("case", choices=("wind", "face"))
    scan.add_argument("states", nargs="+")
    scan.add_argument("--blender", type=Path, default=BLENDER)
    scan.add_argument("--timeout", type=int, default=35)
    args = parser.parse_args()
    if args.cmd == "freeze":
        freeze(args.output)
    else:
        capture(args.frozen, args.output, args.blender, args.timeout, args.case, args.states)


if __name__ == "__main__":
    main()
