"""Admit original-pixel projection on archived Face and inspect Wind without a target.

Run `python projection026.py <new-private-directory>` on the archive host.
Each case starts a clean, read-only Blender on a verified private input copy.
"""

from copy import deepcopy
from hashlib import file_digest
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns
import types


ARCHIVES = Path("D:/HumanEye/runs")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
REPO = Path(__file__).resolve().parents[2]
FACE = ARCHIVES / "M6-PLUGIN-REFINE-VISIBLE-CHANGE-025/face_engineering_001"
WIND = ARCHIVES / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/fixture"
VIEW = ARCHIVES / "M6-PLUGIN-DENT-MEASURE-AND-VIEW-023"
FILES = {
    "face_mesh": (FACE / "native/input.blend", "a0d2c95d87b5187060df2b2d0a03acbddeebcb847b66087afa2b15e934ceeb6e"),
    "face_settings": (FACE / "TRIAL_SERVICE.json", "5a776c79e528884d02901f2f8ea826888e17954b6a0ddb31cc07a508566b9221"),
    "wind_mesh": (WIND / "before.blend", "0cd714cd972ad89ea56d2d66cdba15f9f0802d943bc01185d7dd93dceab3b7a3"),
    "wind_registration": (WIND / "REGISTRATION.json", "d363bdbc803802592f64b75415b657078a7c759386013af288498e125297eb00"),
    "wind_visual": (VIEW / "view_settings/WIND_VISUAL.json", "cfdc0b39e1c9485916f85decba355997f67c7752c7d0298be12b0e953be25621"),
    "wind_witness": (VIEW / "view_native_005/NATIVE_CAMERA_WITNESS.json",
                     "59e7c313e0d6c32ba908f0cb3bcf9fd171f20d2a53216a12f6415da5c240632e"),
}


def pin(path):
    with path.open("rb") as stream:
        return {"path": str(path), "sha256": file_digest(stream, "sha256").hexdigest(),
                "bytes": path.stat().st_size}


def verify_path(name):
    path, digest = FILES[name]
    if pin(path)["sha256"] != digest:
        raise ValueError(f"Archived input digest changed: {name}")
    return path


def config(name):
    return json.loads(verify_path(name).read_bytes())


def write(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def native_views(sparse, visual, obj, mesh, config, points, axis, unit_mm):
    import bpy
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    import numpy as np

    source = bpy.context.scene
    meshes, _, _ = visual.context(source, obj, mesh.geometry())
    matrix_receipts = sparse.camera_receipts(config)
    frames = {}
    with visual._studio(config, source, meshes) as (scene, camera):
        for role, pose in config["views"].items():
            receipt = visual._set_camera(scene, camera, pose, config["size"])
            if receipt != matrix_receipts[role]:
                raise ValueError("Independent studio changed camera")
            size = config["size"]
            gaze = camera.matrix_world.to_quaternion() @ Vector((0, 0, -1))
            head = camera.matrix_world.translation
            point_checks = {}
            with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
                dg = bpy.context.evaluated_depsgraph_get()
                for label, (point, polygon) in points.items():
                    location = Vector(point)
                    original = world_to_camera_view(scene, camera, location)
                    displaced = world_to_camera_view(scene, camera, Vector(point + axis / unit_mm))
                    px = np.array([original.x * size, (1 - original.y) * size])
                    dpx = np.array([displaced.x - original.x, original.y - displaced.y]) * size
                    product = sparse.project_pixel(receipt, point)
                    diff = float(np.max(np.abs(px - product[1])))
                    if diff > .01:
                        raise ValueError("Mathematical projection differs from native camera")
                    point_result = dict(world=point.tolist(), full_pixel=px.tolist(), crop_pixel=product[0],
                                        native_projection_max_error_px=diff, one_mm_axis_motion_px=dpx.tolist(),
                                        one_mm_axis_motion_px_norm=float(np.linalg.norm(dpx)))
                    if polygon is not None:
                        depth = float((location - head).dot(gaze))
                        start = location - gaze * (depth - camera.data.clip_start)
                        hit, hit_at, normal, face, subject, _ = scene.ray_cast(dg, start, gaze,
                            distance=min(camera.data.clip_end, depth + .001) - camera.data.clip_start)
                        same = hit and subject.original == obj
                        point_result.update(hit=hit, same_source_object=same,
                            first_object=subject.name if hit else None, first_polygon=face if hit else None,
                            native_expected_polygon=polygon, matching_point=same and face == polygon,
                            first_hit_gap_mm=float((hit_at - location).length * unit_mm) if hit else None,
                            first_hit_normal_dot_outward=float(np.dot(normal, axis)) if hit else None)
                    point_checks[label] = point_result
            frames[role] = dict(camera=receipt, points=point_checks)
    return frames


def face_controls(sparse, native, obj, scope, config, point, proof):
    import bpy
    from mathutils import Vector
    import numpy as np

    unit_mm = scope["metres"] * 1000

    def guide(step, cameras, settings):
        row = {role: [round(v * 8) / 8 for v in sparse.project_pixel(cameras[role],
               point + step * scope["direction"] / unit_mm)[0]] for role in sparse.DETAIL_VIEWS}
        return {"target_id": "projection_control", "provenance": "simulated_operator_intent",
                "registration": sparse.registration_binding(scope["original"], proof, settings),
                "points": [{"triangle": proof["source_triangle"], "barycentric": proof["barycentric"],
                            "target_pixels": row}]}

    def measure(target, settings=None):
        if target is not None:
            sparse.validate_sparse_targets({"guides": [target]})
        return sparse.infer_sparse_targets(scope, obj, target, settings)

    cameras = sparse.camera_receipts(config)
    goal = guide(1., cameras, config)
    contradictory = deepcopy(goal)
    contradictory["points"][0]["target_pixels"]["front"][0] += 2
    edge = deepcopy(goal)
    edge["points"][0]["target_pixels"]["front"][0] = .25
    stale_geometry = deepcopy(goal)
    stale_geometry["registration"]["geometry_sha256"] = "f" * 64
    shifted_crop = deepcopy(config)
    shifted_crop["views"]["front"]["crop"][0] += 1
    duplicated_camera = deepcopy(config)
    duplicated_camera["views"]["target_angle"] = deepcopy(config["views"]["front"])
    far = deepcopy(config)
    for role in sparse.DETAIL_VIEWS:
        far["views"][role]["scale"] = 20
    rows = {
        "positive": measure(goal),
        "arrival": measure(guide(0., cameras, config)),
        "inward": measure(guide(-1., cameras, config)),
        "missing": measure(None),
        "conflicting": measure(contradictory),
        "crop_edge": measure(edge),
        "stale_crop": measure(goal, shifted_crop),
        "stale_geometry": measure(stale_geometry),
        "duplicate_camera": measure(guide(1., sparse.camera_receipts(duplicated_camera), duplicated_camera), duplicated_camera),
        "underconstrained_zoom": measure(guide(1., sparse.camera_receipts(far), far), far),
    }
    bpy.context.view_layer.update()
    live_scene = bpy.context.scene
    scope.update(frame=native.frame_identity(live_scene), dirty=False, writing=False)
    before_objects = set(bpy.data.objects)
    before_scenes = set(bpy.data.scenes)
    before_manifest = native.scene_manifest(live_scene)
    handler_state = native.state_for()
    handler_state["scope"] = scope
    try:
        rows["repeated_bound_read"] = measure(goal)
        bpy.context.view_layer.update()
        quiet = (not scope["dirty"] and native.frame_identity(live_scene) == scope["frame"]
                 and native.scene_manifest(live_scene) == before_manifest
                 and set(bpy.data.objects) == before_objects and set(bpy.data.scenes) == before_scenes)
    finally:
        handler_state["scope"] = None
    if not quiet or rows["repeated_bound_read"]["status"] != "qualified":
        raise ValueError("A sparse read dirtied the armed native scene or failed to repeat")

    transform = np.array(cameras["front"]["world_camera"])
    block_at = point + .02 * transform[:3, 2]
    right, up = .002 * transform[:3, 0], .002 * transform[:3, 1]
    data = bpy.data.meshes.new("Test-only front occluder")
    data.from_pydata([Vector(block_at + dr * right + du * up) for dr, du in [(-1, -1), (1, -1), (0, 1)]],
                     [], [(0, 1, 2)])
    blocker = bpy.data.objects.new("Test-only front occluder", data)
    bpy.context.scene.collection.objects.link(blocker)
    try:
        rows["occluded"] = measure(goal)
        blocker.hide_render = True
        bpy.context.view_layer.update()
        rows["viewport_only_occluder"] = measure(goal)
        blocker.hide_render = False
        blocker.hide_set(True)
        bpy.context.view_layer.update()
        rows["render_only_occluder"] = measure(goal)
    finally:
        bpy.data.objects.remove(blocker, do_unlink=True)
        bpy.data.meshes.remove(data)
    state = {k: (v["status"], v.get("reason", "").removeprefix("local_refine_sparse_")) for k, v in rows.items()}
    expected_reasons = {
        "inward": "target_requires_non_authorized_inward_move", "missing": "no_authorized_target",
        "conflicting": "target_conflicts_with_registered_axis", "crop_edge": "point_or_goal_outside_registered_crop",
        "stale_crop": "target_registration_changed_rebind_required", "stale_geometry": "target_registration_changed_rebind_required",
        "duplicate_camera": "independent_camera_angles_required", "underconstrained_zoom": "axial_range_underconstrained",
        "occluded": "source_point_occluded_unresolved_or_wrong_layer",
        "viewport_only_occluder": "registered_viewport_and_render_geometry_differ",
        "render_only_occluder": "registered_viewport_and_render_geometry_differ",
    }
    lo, hi = rows["positive"]["points"][0]["interval_mm"]
    at_boundary = sparse._projected_interval((0., 0.), (10., 0.), (.5, .5))
    if (state["positive"][0] != "qualified" or not lo <= 1. <= hi
            or state["arrival"][0] != "unchanged" or at_boundary != (0., .1)
            or any(state[k] != ("insufficient_evidence", reason) for k, reason in expected_reasons.items())):
        raise ValueError(f"Unqualified projection results: {state}")
    return {"status": "pass", "controls": rows, "closed_pixel_window_at_boundary_mm": at_boundary,
            "repeated_bound_read_left_native_scope_and_scene_ids_unchanged": quiet}


def worker(case, folder):
    import bpy
    import numpy as np

    package = types.ModuleType("human_eye_plugin")
    package.__path__ = [str(REPO / "human_eye_plugin")]
    sys.modules[package.__name__] = package
    from human_eye_plugin import local_refine_native as native, local_refine_sparse as sparse, local_refine_visual as visual

    start = perf_counter_ns()
    if case == "face":
        setup = config("face_settings")["local_refine"]
        proof, settings = setup["registration"], setup["visual"]
    else:
        proof, settings = config("wind_registration"), config("wind_visual")
    obj = bpy.context.scene.objects[proof["object_name"]]
    original_mode = obj.mode
    if original_mode != "OBJECT":
        if bpy.context.object != obj or bpy.ops.object.mode_set(mode="OBJECT") != {"FINISHED"}:
            raise ValueError("Unable to read archived mesh in Object mode")
        bpy.context.view_layer.update()
    mesh = native.mesh_read(obj)
    _, axis, eligible, hard, metres, radius = native.registered_surface(mesh, obj, proof)
    point = np.asarray(proof["barycentric"]) @ mesh.world[mesh.faces[proof["source_triangle"]]]
    world_points = {"registered_skin": (point, proof["source_polygon"])}
    if case == "wind":
        for label, included in hard.items():
            world_points[label + "_geometry_centroid"] = (np.mean(mesh.world[included], axis=0), None)
    frames = native_views(sparse, visual, obj, mesh, settings, world_points, axis, metres * 1000)
    common = {"frames": frames, "binding": sparse.registration_binding(mesh, proof, settings),
              "registered_outward": axis.tolist(), "original_editor_mode": original_mode,
              "protected_counts": {k: int(v.sum()) for k, v in hard.items()}}
    if case == "face":
        weights, _, _ = native.brush(mesh, point, eligible, proof["source_vertices"], radius, metres)
        scope = {"sparse_registration": proof, "sparse_visual": settings, "original": mesh, "direction": axis,
                 "eligible": eligible, "weights": weights, "hard": hard, "metres": metres, "radius": radius,
                 "active": None, "ref": "isolated_projection_controls"}
        result = face_controls(sparse, native, obj, scope, settings, point, proof)
    else:
        witness = config("wind_witness")["before"]["views"]
        checks = {k: value["points"]["registered_skin"] for k, value in frames.items()}
        shifts = {k: v["one_mm_axis_motion_px_norm"] for k, v in checks.items()}
        if (not all(v["matching_point"] and v["first_hit_gap_mm"] <= .002 for v in checks.values())
                or any(math.dist(v["full_pixel"], witness[k]["full_pixel"]) > .01 for k, v in checks.items())
                or not (shifts["front"] < .01 and shifts["portrait"] < .01 and shifts["target_angle"] > 10)):
            raise ValueError("Observed Wind landmark or native displacement evidence disagrees with archive")
        portrait = frames["portrait"]["points"]
        x = portrait["registered_skin"]["full_pixel"][0]
        other = portrait["contralateral_eye_geometry_centroid"]["full_pixel"][0]
        mid = settings["size"] / 2
        if not other < mid < x:
            raise ValueError("Protected contralateral eye did not independently occupy the opposite image half")
        result = {"status": "pass", "observability_only": True, "target_provided": False,
                  "projected_axial_motion_px_per_mm": shifts, "configured_side_guide": settings["sides"],
                  "source_side_in_portrait": "screen_right",
                  "configured_character_side_for_source": settings["sides"]["screen_right"],
                  "anatomical_side_independently_verified": False,
                  "limits": ["Normal/sheeny shading does not provide a signed depth target.",
                             "Visibility relates to this registered source face; other polygons, thin layers and rows are unverified.",
                             "The studio image half is a framing fact; anatomical nomenclature inherited from the registered side guide remains conditional."]}
    if native.mesh_read(obj).geometry() != mesh.geometry():
        raise ValueError("Read-only source geometry changed")
    write(folder / "RESULT.json", {**common, **result, "elapsed_ns": perf_counter_ns() - start})


def run(out):
    out.mkdir(exist_ok=False)
    reports = {}
    for case in ("face", "wind"):
        start = perf_counter_ns()
        source = verify_path(case + "_mesh")
        folder = out / case
        folder.mkdir()
        local = folder / "input.blend"
        shutil.copyfile(source, local)
        profile = folder / "profile"
        profile.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
        for name in ("BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_DATAFILES", "TEMP", "TMP"):
            env[name] = str(profile)
        command = [str(BLENDER), "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
                   str(local), "--python-exit-code", "21", "--python", str(Path(__file__).resolve()),
                   "--", case, str(folder)]
        before = pin(local)
        with (folder / "BLENDER.log").open("xb") as stream:
            result = subprocess.run(command, env=env, cwd=folder, stdin=subprocess.DEVNULL, stdout=stream,
                                    stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW,
                                    timeout=90, check=False)
        after = pin(local)
        reports[case] = {"exit_code": result.returncode, "elapsed_ns": perf_counter_ns() - start,
                         "input_sha256": before["sha256"], "scene_file_unchanged": before == after,
                         "source": pin(verify_path(case + "_mesh")), "log": pin(folder / "BLENDER.log")}
        if (folder / "RESULT.json").is_file():
            reports[case]["result"] = pin(folder / "RESULT.json")
        write(folder / "PROCESS.json", reports[case])
    write(out / "INDEX.json", {"cases": reports, "blender": pin(BLENDER), "script": pin(Path(__file__).resolve()),
                              "inputs": {key: pin(verify_path(key)) for key in FILES}})
    if any(row["exit_code"] or not row["scene_file_unchanged"] or "result" not in row for row in reports.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    if "--" in sys.argv:
        role, path = sys.argv[sys.argv.index("--") + 1:]
        worker(role, Path(path))
    else:
        run(Path(sys.argv[1]).resolve())
