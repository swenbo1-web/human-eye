"""Realize a frozen parent-triangle refinement in an isolated Blender copy."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import importlib
import json
import os
import sys
from time import perf_counter_ns, sleep
from types import ModuleType

import bpy
from mathutils import Vector
import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_yanyite_patch_060"))
from native060 import capture, rows, uv


SOURCE_SHA = "afcd55c6cfcfbe8d316417d0aa47e45628742d2dd478499c1c9b2c811414cb00"
VISUAL_SHA = "781c2bd4ccf0c982b6c5cef632c58f0a5af1188f0367ab979f9518c8ef485c6c"
SOURCE_GEOMETRY_SHA = "b02eee1d6f4a79e42da2e8067eb69275d997368c55e176f687c291aa8dc58705"
DETAIL_KEY = "061 · Under-eye surface detail"
ARCHIVE = "061 · Original Character mesh (archived)"


def need(value, reason):
    if not value:
        raise ValueError(reason)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    with path.open("x", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, indent=2)


def stock(job):
    package = ModuleType("_m6_061_stock")
    package.__path__ = [str(Path(job["product"]) / "human_eye_plugin")]
    sys.modules[package.__name__] = package
    return {key: importlib.import_module(package.__name__ + ".local_refine_" + key)
            for key in ("native", "visual", "contact")}


def validate_division(given):
    bary = np.array([*np.eye(3).tolist(), *[p["barycentric"] for p in given["interior"]]], np.float64)
    cells = np.array(given["triangles"], np.int32)
    need(bary.shape == (3 + len(given["interior"]), 3) and len(bary) > 3
         and np.isfinite(bary).all() and (bary[3:] > 0).all()
         and np.allclose(bary.sum(axis=1), 1, rtol=0., atol=1e-12), "Invalid parent-triangle material coordinates")
    need(cells.ndim == 2 and cells.shape[1] == 3 and (cells >= 0).all() and (cells < len(bary)).all()
         and len(set(map(tuple, np.sort(cells, axis=1)))) == len(cells)
         and set(cells.flat) == set(range(len(bary))), "Invalid child triangles or their control rows")
    oriented_area = np.linalg.det(bary[cells])
    need((oriented_area > 0.).all() and abs(oriented_area.sum()-1.) < 1e-12, "Child triangles do not cover parent with correct orientation")
    edges = Counter((int(a), int(b)) for f in cells for a, b in zip(f, np.roll(f, -1)))
    boundary = {(0, 1), (1, 2), (2, 0)}
    need(all(edges[edge] == 1 and edges[edge[::-1]] == 0 for edge in boundary)
         and all(n == 1 and (edge in boundary or edges[edge[::-1]] == 1) for edge, n in edges.items()),
         "Child edges do not close on the untouched parent boundary")
    lift = np.array([p["lift_mm"] for p in given["interior"]], np.float64)
    need(np.isfinite(lift).all() and (lift >= 0).all() and (lift <= 1.02).all(), "Unapproved outward displacement")
    return bary, cells, lift


def lineage_plan(source, plan):
    source.calc_loop_triangles()
    original = rows(source.vertices, "co", 3, np.float32)
    triangles = rows(source.loop_triangles, "vertices", 3, np.int32)
    tri_loops = rows(source.loop_triangles, "loops", 3, np.int32)
    tri_parents = rows(source.loop_triangles, "polygon_index", 1, np.int32)
    subdivisions = {part["source_triangle"]: validate_division(part) for part in plan["subdivisions"]}
    need(subdivisions and len(subdivisions) == len(plan["subdivisions"])
         and all(0 <= i < len(triangles) for i in subdivisions), "Missing or duplicated native source triangle")
    affected_polygons = {int(tri_parents[i]) for i in subdivisions}
    # All source corners remain exact. Only interior children add control rows.
    proposed = list(map(tuple, original))
    lift_mm = [0.] * len(original)
    face_vertices, polygon_origin, parent_triangle, loop_origin, loop_weights = [], [], [], [], []
    untouched, new_controls = [], []

    def face(vertices, old_polygon, old_triangle, parents, weights):
        face_vertices.append(tuple(map(int, vertices)))
        polygon_origin.append(int(old_polygon))
        parent_triangle.append(int(old_triangle))
        loop_origin.extend(parents)
        loop_weights.extend(weights)

    triangles_by_polygon = {}
    for triangle, polygon in enumerate(tri_parents):
        if polygon in affected_polygons:
            triangles_by_polygon.setdefault(int(polygon), []).append(triangle)
    original_vertex_count = len(original)
    for p in source.polygons:
        if p.index not in affected_polygons:
            untouched.append(len(face_vertices))
            old = list(p.loop_indices)
            face(p.vertices, p.index, -1, [(j, j, j) for j in old], [(1., 0., 0.)] * len(old))
            continue
        for triangle in triangles_by_polygon[p.index]:
            corners = triangles[triangle]
            original_loops = tri_loops[triangle].tolist()
            if triangle not in subdivisions:
                # The adjacent triangle retains the original evaluated diagonal of a source quad.
                face(corners, p.index, triangle, [original_loops] * 3, np.eye(3))
                continue
            bary, cells, lift = subdivisions[triangle]
            new = list(range(len(proposed), len(proposed)+len(lift)))
            proposed.extend(tuple(point) for point in bary[3:] @ original[corners].astype(np.float64))
            lift_mm.extend(lift)
            new_controls.extend((vertex, triangle, weights.tolist()) for vertex, weights in zip(new, bary[3:]))
            control = np.array([*corners, *new], dtype=np.int32)
            for child in cells:
                face(control[child], p.index, triangle, [original_loops] * 3, bary[child])
    return (np.asarray(proposed, dtype=np.float32), face_vertices, np.asarray(polygon_origin),
            np.asarray(parent_triangle), np.asarray(loop_origin), np.asarray(loop_weights),
            np.asarray(lift_mm), untouched, new_controls, original_vertex_count)


def inherit_attributes(original, derived, polygon_origin, loop_origin, weights):
    def interpolate(values):
        selected = values[loop_origin]
        return np.einsum("ij,ij...->i...", weights, selected).astype(np.float32)

    for mat in original.materials:
        derived.materials.append(mat)
    for name, setter, dtype in (("material_index", "material_index", np.int32), ("use_smooth", "use_smooth", np.bool_)):
        derived.polygons.foreach_set(setter, rows(original.polygons, name, 1, dtype)[polygon_origin])
    for old_uv in original.uv_layers:
        new_uv = derived.uv_layers.new(name=old_uv.name, do_init=False)
        new_uv.uv.foreach_set("vector", interpolate(rows(old_uv.uv, "vector", 2, np.float32)).reshape(-1))
        new_uv.active_render = old_uv.active_render
        new_uv.active_clone = old_uv.active_clone
    derived.uv_layers.active_index = original.uv_layers.active_index
    sharp = {tuple(sorted(edge.vertices)) for edge in original.edges if edge.use_edge_sharp}
    for edge in derived.edges:
        edge.use_edge_sharp = tuple(sorted(edge.vertices)) in sharp
    uv_names = {layer.name for layer in original.uv_layers}
    copied = []
    for attribute in original.attributes:
        if attribute.is_internal or attribute.name in uv_names or attribute.name in {
                "position", "material_index", "sharp_face", "sharp_edge", "custom_normal"}:
            continue
        need(attribute.domain == "CORNER" and attribute.data_type in {"FLOAT", "FLOAT_VECTOR"},
             "Unsupported authored source attribute " + attribute.name)
        prop, width = ("value", 1) if attribute.data_type == "FLOAT" else ("vector", 3)
        values = interpolate(rows(attribute.data, prop, width, np.float32))
        clone = derived.attributes.new(attribute.name, attribute.data_type, attribute.domain)
        clone.data.foreach_set(prop, values.reshape(-1))
        need(np.array_equal(rows(clone.data, prop, width, np.float32), values), "Authored attribute round-trip changed")
        copied.append(attribute.name)
    authored = rows(original.corner_normals, "vector", 3, np.float32)
    expect = interpolate(authored)
    expect /= np.linalg.norm(expect, axis=1)[:, None]
    derived.normals_split_custom_set(expect.tolist())
    derived.update()
    actual = rows(derived.corner_normals, "vector", 3, np.float32)
    drift = np.linalg.norm(actual.astype(np.float64)-expect, axis=1)
    return {"normal_authored": derived.has_custom_normals, "corner_normal_vector_drift_max": float(drift.max()),
            "corner_normal_vector_drift_p99": float(np.quantile(drift, .99)), "interpolated_mask_attributes": copied}


def render(work, config, visual):
    scene = bpy.context.scene
    size = config["size"]
    settings = {prop: getattr(scene.render, prop) for prop in ("engine", "resolution_percentage", "resolution_x",
                                                               "resolution_y", "film_transparent", "filepath")}
    image_settings = {prop: getattr(scene.render.image_settings, prop) for prop in ("file_format", "color_mode")}
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    camera_data = bpy.data.cameras.new("061 registered camera")
    camera_data.type = "ORTHO"
    camera_data.clip_start = .001
    camera_data.clip_end = 100.
    camera = bpy.data.objects.new("061 registered camera", camera_data)
    original_camera = scene.camera
    scene.collection.objects.link(camera)
    scene.camera = camera
    reports = {}
    for role in ("front", "target_angle", "portrait"):
        readback = visual._set_camera(scene, camera, config["views"][role], size)
        begin = perf_counter_ns()
        image = work / (role + ".png")
        scene.render.filepath = str(image)
        bpy.ops.render.render(write_still=True)
        reports[role] = {"camera": readback, "sha256": digest(image), "bytes": image.stat().st_size,
                         "path": str(image), "wall_ns": perf_counter_ns()-begin, "clip_start": camera_data.clip_start,
                         "clip_end": camera_data.clip_end}
    scene.camera = original_camera
    for prop, value in settings.items():
        setattr(scene.render, prop, value)
    for prop, value in image_settings.items():
        setattr(scene.render.image_settings, prop, value)
    bpy.data.objects.remove(camera, do_unlink=True)
    bpy.data.cameras.remove(camera_data)
    dump(work / "IMAGES.json", reports)


def emit_contact(work, module):
    snapshot = module.snapshot(bpy.context.evaluated_depsgraph_get())
    meshes = snapshot.pop("meshes")
    arrays, recorded = {}, []
    for i, (identity, mesh) in enumerate(meshes.items()):
        tag = f"mesh_{i:03d}_"
        recorded.append({"identity": identity, "fields": list(mesh), "tag": tag})
        arrays.update({tag + key: value for key, value in mesh.items()})
    with (work / "CONTACT.npz").open("xb") as out:
        np.savez_compressed(out, **arrays)
    scene = bpy.context.scene
    dump(work / "CONTACT.json", {"context": snapshot, "meshes": recorded, "pid": os.getpid(),
                                  "frame": [scene.frame_current, scene.frame_subframe],
                                  "arrays_sha256": digest(work / "CONTACT.npz")})
    return {**snapshot, "meshes": meshes}


def derive(obj, source, plan, work):
    vertices, faces, parents, source_tri, old_loops, weights, lift, untouched, controls, n_old = lineage_plan(source, plan)
    target = bpy.data.meshes.new("061 · Locally refined Character")
    target.from_pydata(vertices.tolist(), [], faces, shade_flat=False)
    need(not target.validate(verbose=False, clean_customdata=False), "Blender repaired generated topology")
    shading = inherit_attributes(source, target, parents, old_loops, weights)
    need(shading["normal_authored"], "Original authored shading normals were lost")
    original_corners = len(source.loops)
    vector = np.asarray(plan["outward_world"], dtype=np.float64)
    need(vector.shape == (3,) and abs(np.linalg.norm(vector)-1.) < 1e-12, "Unregistered outward vector")
    axis_local = vector @ np.linalg.inv(np.asarray(obj.matrix_world, dtype=np.float64)[:3, :3]).T
    intended = (vertices.astype(np.float64) + (lift / 1000.)[:, None] * axis_local[None, :]).astype(np.float32)
    source.name = ARCHIVE
    source.use_fake_user = True
    obj.data = target
    obj.shape_key_add(name="Basis", from_mix=False)
    detail = obj.shape_key_add(name=DETAIL_KEY, from_mix=False)
    detail.data.foreach_set("co", intended.reshape(-1))
    detail.value = 0.
    bpy.context.view_layer.update()
    need(np.array_equal(rows(target.vertices, "co", 3, np.float32), vertices), "Local basis positions changed")
    with (work / "LINEAGE.npz").open("xb") as out:
        np.savez_compressed(out, parent_polygon=parents, parent_triangle=source_tri, original_loop_ids=old_loops,
                            original_loop_weights=weights, original_vertices=np.arange(n_old, dtype=np.int32),
                            unchanged_polygons=np.array(untouched), lift_mm=lift,
                            new_vertex=np.asarray([row[0] for row in controls], dtype=np.int32),
                            new_vertex_parent_triangle=np.asarray([row[1] for row in controls], dtype=np.int32),
                            new_vertex_parent_barycentric=np.asarray([row[2] for row in controls], dtype=np.float64))
    dump(work / "LINEAGE.json", {"original_vertices": n_old, "original_loops": original_corners,
                               "original_polygons": len(source.polygons), "derived_vertices": len(target.vertices),
                               "derived_polygons": len(target.polygons), "derived_loops": len(target.loops),
                               "archive": source.name, "archive_rendered_uses": sum(o.data == source for o in bpy.context.scene.objects if o.type=="MESH"),
                               "key": DETAIL_KEY, "shading": shading, "arrays_sha256": digest(work / "LINEAGE.npz")})
    return detail


def weights_layer(obj):
    need(obj.data.shape_keys is not None and obj.data.shape_keys.use_relative,
         "Missing relative research-only shape key")
    named = obj.data.shape_keys.key_blocks
    key = named.get(DETAIL_KEY)
    archive = bpy.data.meshes.get(ARCHIVE)
    need(len(named) == 2 and key is not None and key.relative_key == named["Basis"] and not key.mute and not key.vertex_group
         and archive is not None and archive.use_fake_user and not any(o.data == archive for o in bpy.context.scene.objects if o.type == "MESH"),
         "Research layer or archived original identity changed")
    return key


def trial(work, job, obj, actual_file, config, modules):
    authorization = Path(job["zero_qualification"])
    need(digest(authorization) == job["zero_qualification_sha256"], "Invalid zero-height qualification pin")
    qualified = json.loads(authorization.read_bytes())
    need(qualified["status"] == "authorize_one_isolated_trial" and qualified["zero_sha256"] == job["source_sha256"],
         "The zero-height scene was not authorized for activation")
    key = weights_layer(obj)
    need(key.value == 0., "The first trial requires a genuine zero-height base")
    (work / "states").mkdir()
    base, active = work / "states/zero", work / "states/detail"
    capture(base, obj.name, job["source_sha256"], "zero_reopened_before_trial")
    old_contact = emit_contact(base, modules["contact"])
    key.value = 1.
    bpy.context.view_layer.update()
    accepted = False
    result = {"status": "refused_no_delivery", "actual_activations": 1}
    try:
        capture(active, obj.name, job["source_sha256"], "detail_enabled_staged")
        new_contact = emit_contact(active, modules["contact"])
        exact = modules["contact"].verify(old_contact, new_contact, obj.name)
        dump(work / "CONTACT_COMPARE.json", exact)
        if exact["status"] != "pass" or not exact["changed_vertex_count"]:
            return {**result, "reason": "actual_endpoint_contact_or_orientation_not_clear"}
        render(active, config, modules["visual"])
        request = {"actual_contact": digest(work / "CONTACT_COMPARE.json"), "actual_coordinates": digest(active / "NATIVE.npz"),
                   "source_sha256": digest(actual_file), "review_images": digest(active / "IMAGES.json")}
        dump(work / "AWAIT_INDEPENDENT_GATE.json", request)
        deadline = perf_counter_ns() + 180_000_000_000
        decision_path = work / "INDEPENDENT_GATE.json"
        while not decision_path.is_file() and perf_counter_ns() < deadline:
            sleep(.1)
        if not decision_path.is_file():
            return {**result, "reason": "independent_live_gate_missing_or_timed_out"}
        decision = json.loads(decision_path.read_bytes())
        if decision.get("binding") != request or decision.get("status") != "allow_research_save":
            return {**result, "reason": "independent_live_gate_refused_or_identity_mismatch"}
        out = work / "detail.blend"
        need(not out.exists() and key.value == 1. and digest(actual_file) == job["source_sha256"], "Staged source or trial changed")
        bpy.ops.wm.save_as_mainfile(filepath=str(out), check_existing=False, relative_remap=False)
        accepted = True
        return {"status": "saved_requires_independent_cold_toggle", "detail_blend": str(out),
                "detail_sha256": digest(out), "actual_activations": 1}
    finally:
        if not accepted:
            key.value = 0.
            bpy.context.view_layer.update()
            restored = work / "states/rolled_back"
            capture(restored, obj.name, job["source_sha256"], "rolled_back_after_refusal")
            with (np.load(base / "NATIVE.npz", allow_pickle=False) as a,
                  np.load(restored / "NATIVE.npz", allow_pickle=False) as b):
                need(set(a.files) == set(b.files) and all(np.array_equal(a[v], b[v]) for v in a.files), "Failed to restore exact zero baseline")


def reopen(work, job, obj):
    key = weights_layer(obj)
    need(key.value == 1., "Independently reopened file has no active research detail")
    (work / "states").mkdir()
    states = work / "states"
    for label, value in (("enabled", 1.), ("disabled", 0.), ("enabled_again", 1.)):
        key.value = value
        bpy.context.view_layer.update()
        capture(states / label, obj.name, job["source_sha256"], label)
    with (np.load(states / "enabled/NATIVE.npz", allow_pickle=False) as first,
          np.load(states / "disabled/NATIVE.npz", allow_pickle=False) as off,
          np.load(states / "enabled_again/NATIVE.npz", allow_pickle=False) as last):
        need(set(first.files) == set(last.files) == set(off.files)
             and all(np.array_equal(first[v], last[v]) for v in first.files)
             and np.array_equal(off["base_local"], off["local"])
             and not np.array_equal(first["local"], off["local"]), "Actual fresh on/off/on verification failed")
    archive = bpy.data.meshes[ARCHIVE]
    archive.calc_loop_triangles()
    authored = archive.attributes["custom_normal"]
    archive_arrays = {"local": rows(archive.vertices, "co", 3, np.float32),
                      "triangles": rows(archive.loop_triangles, "vertices", 3, np.int32),
                      "triangle_loops": rows(archive.loop_triangles, "loops", 3, np.int32),
                      "polygons": rows(archive.loop_triangles, "polygon_index", 1, np.int32),
                      "loop_vertices": rows(archive.loops, "vertex_index", 1, np.int32),
                      "loop_uvs": uv(archive)[1],
                      "polygon_material": rows(archive.polygons, "material_index", 1, np.int32),
                      "authored_normals": np.asarray([tuple(row.value) for row in authored.data], dtype=np.int16)}
    with (work / "ARCHIVED_MESH.npz").open("xb") as out:
        np.savez_compressed(out, **archive_arrays)
    return {"status": "independent_cold_toggle_pass", "toggle_sequence": [1, 0, 1], "actual_writes_to_delivery_file": 0,
            "archived_datablock": ARCHIVE, "archived_arrays_sha256": digest(work / "ARCHIVED_MESH.npz")}


def physical_foreground(work, job, obj, config, contact):
    key = weights_layer(obj)
    need(key.value == 0., "The foreign foreground control may only use the disabled research derivative")
    lineage_path = Path(job["lineage"])
    need(digest(lineage_path) == job["lineage_sha256"], "The foreign foreground witness has no fixed source locus")
    with np.load(lineage_path, allow_pickle=False) as lineage:
        # At the first frozen marked carrier's actual positive control. No choice by the result.
        vertex = int(np.flatnonzero(lineage["lift_mm"] > 0.)[0])
        child = int(np.flatnonzero(lineage["new_vertex"] == vertex)[0])
        source_triangle = int(lineage["new_vertex_parent_triangle"][child])
        bary = lineage["new_vertex_parent_barycentric"][child].tolist()
    pose = config["views"]["front"]
    back = Vector(pose["back"]).normalized()
    origin_position = obj.matrix_world @ obj.data.vertices[vertex].co
    ray_origin = origin_position + back * 3.
    scene = bpy.context.scene

    def first():
        hit, point, normal, polygon, owner, _ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(),
                                                               ray_origin, -back, distance=6.)
        return {"hit": bool(hit), "position": list(point) if hit else None, "polygon": int(polygon) if hit else None,
                "object": owner.original.name_full if hit else None}

    initial = first()
    need(initial["object"] == obj.name and (Vector(initial["position"])-origin_position).length <= 2.e-6,
         "The actual registered moving control is not reliably first before the blocker")
    basis = Vector((1., 0., 0.)) if abs(back.x) < .9 else Vector((0., 1., 0.))
    across = back.cross(basis).normalized()
    up = back.cross(across).normalized()
    center = origin_position + back * .003
    angles = np.arange(12) * (2*np.pi/12)
    vertices = [center + .00024 * (across * np.cos(angle) + up * np.sin(angle)) for angle in angles]
    name = "061 independent narrow foreground"
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], [list(range(len(vertices)))])
    blocker = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(blocker)
    bpy.context.view_layer.update()
    covered = first()
    need(covered["object"] == name, "The actual first surface did not switch to the physical foreground")
    capture(work, obj.name, job["source_sha256"], "disabled_baseline_with_temporary_control")
    emit_contact(work, contact)
    dump(work / "PHYSICAL_FOREGROUND.json", {"status":"pass","radius_mm":.24,"distance_toward_camera_mm":3.,
                                             "point_control_id": vertex,"parent_triangle":source_triangle,
                                             "parent_barycentric":bary,"ray_origin":list(ray_origin),"ray_direction":list(-back),
                                             "first_before":initial,"first_with_blocker":covered,"shape_key_value":key.value,
                                             "outputs_blend_written":0})
    return {"status":"foreground_first_layer_control_pass","nonzero_activations":0,"outputs_blend_written":0}


def main(job_path):
    start = perf_counter_ns()
    work = job_path.parent
    job = json.loads(job_path.read_bytes())
    if "runner_sha256" in job:
        need(digest(__file__) == job["runner_sha256"], "Actual child source changed")
    actual_file = Path(bpy.data.filepath).resolve(strict=True)
    need(actual_file == Path(job["input"]).resolve(strict=True) and digest(actual_file) == job["source_sha256"], "Wrong actual isolated .blend")
    visual_path = Path(job["visual"])
    need(digest(visual_path) == VISUAL_SHA, "Registered camera manifest changed")
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    bpy.context.preferences.filepaths.save_version = 0
    modules = stock(job)
    config = modules["visual"].validate(json.loads(visual_path.read_bytes()))
    scene = bpy.context.scene
    obj = scene.objects["Character"]
    need(scene.unit_settings.scale_length == 1.0 and [scene.frame_current,scene.frame_subframe] == [1,0.], "Original pose or units changed")
    if job["phase"] == "zero":
        need(job["source_sha256"] == SOURCE_SHA and not obj.modifiers and obj.data.shape_keys is None and
             modules["native"].mesh_read(obj).geometry() == SOURCE_GEOMETRY_SHA, "Unqualified original geometry")
        plan_path = Path(job["plan"])
        need(digest(plan_path) == job["plan_sha256"], "Unfrozen numerical plan")
        plan = json.loads(plan_path.read_bytes())
        (work / "states").mkdir()
        original = work / "states/original"
        capture(original, obj.name, SOURCE_SHA, "original_source")
        emit_contact(original, modules["contact"])
        render(original, config, modules["visual"])
        derive(obj, obj.data, plan, work)
        zero = work / "states/zero"
        capture(zero, obj.name, SOURCE_SHA, "derived_unenabled")
        emit_contact(zero, modules["contact"])
        render(zero, config, modules["visual"])
        out = work / "zero.blend"
        need(not out.exists() and not (work / "detail.blend").exists(), "Zero realization output already exists")
        bpy.ops.wm.save_as_mainfile(filepath=str(out), check_existing=False, relative_remap=False)
        result = {"status": "requires_independent_zero_qualification", "zero_blend": str(out), "zero_sha256": digest(out),
                  "actual_key_value": obj.data.shape_keys.key_blocks[DETAIL_KEY].value}
    elif job["phase"] == "detail":
        result = trial(work, job, obj, actual_file, config, modules)
    elif job["phase"] == "reopen":
        result = reopen(work, job, obj)
    elif job["phase"] == "repeat_original":
        need(job["source_sha256"] == SOURCE_SHA and modules["native"].mesh_read(obj).geometry() == SOURCE_GEOMETRY_SHA,
             "Repeat does not use the untouched reference pose")
        render(work, config, modules["visual"])
        result = {"status": "same_source_images_read_only", "images_sha256": digest(work / "IMAGES.json"),
                  "actual_activations": 0, "outputs_blend_written": 0}
    elif job["phase"] == "foreground":
        result = physical_foreground(work, job, obj, config, modules["contact"])
    else:
        raise ValueError("Unknown research phase")
    dump(work / "RESULT.json", {**result, "wall_ns": perf_counter_ns()-start, "pid": os.getpid(),
                                "actual_source_file": str(actual_file),"source_unchanged": digest(actual_file)==job["source_sha256"]})


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
