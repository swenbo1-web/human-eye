"""Capture and selectively exchange true geometry and evaluated loop normals in temporary Blender memory."""

import importlib.util
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Matrix, Vector
import numpy as np


def open_json(path):
    return json.loads(Path(path).read_bytes())


def put(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as out:
        json.dump(value, out, ensure_ascii=False, indent=2, allow_nan=False)


def digest(value):
    return sha256(np.ascontiguousarray(value).tobytes()).hexdigest()


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as file:
        from hashlib import file_digest
        return {"path": str(path), "sha256": file_digest(file, "sha256").hexdigest(), "bytes": path.stat().st_size}


def array(collection, attr, width, dtype):
    result = np.empty(len(collection) * width, dtype)
    collection.foreach_get(attr, result)
    return result.reshape(-1, width) if width > 1 else result


def loader(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def input_object(job):
    scene = bpy.context.scene
    obj = scene.objects[job["object"]]
    source = Path(bpy.data.filepath)
    assert pin(source)["sha256"] == job["source_sha"] and scene.frame_current == 0
    if obj.mode != "OBJECT":
        assert bpy.context.view_layer.objects.active == obj
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    return scene, obj, source


def snapshot(obj, depsgraph):
    actual = obj.evaluated_get(depsgraph)
    mesh = actual.data
    mesh.calc_loop_triangles()
    return {"base": array(obj.data.vertices, "co", 3, np.float32),
            "coords": array(mesh.vertices, "co", 3, np.float32),
            "normal": array(mesh.corner_normals, "vector", 3, np.float32),
            "corners": array(mesh.loops, "vertex_index", 1, np.int32),
            "faces": array(mesh.loop_triangles, "vertices", 3, np.int32),
            "face_loops": array(mesh.loop_triangles, "loops", 3, np.int32),
            "triangle_polygons": array(mesh.loop_triangles, "polygon_index", 1, np.int32),
            "start": array(mesh.polygons, "loop_start", 1, np.int32),
            "total": array(mesh.polygons, "loop_total", 1, np.int32),
            "slots": array(mesh.polygons, "material_index", 1, np.int32),
            "matrix": np.asarray(actual.matrix_world, dtype=np.float64)}


def authored_identity(obj):
    mesh = obj.data
    return {"materials": [(item.name, item.session_uid) for item in mesh.materials],
            "native_polygon_slots": digest(array(mesh.polygons, "material_index", 1, np.int32)),
            "uvs": {layer.name: digest(array(layer.uv, "vector", 2, np.float32)) for layer in mesh.uv_layers},
            "color_attributes": {c.name: digest(array(c.data, "color", 4, np.float32)) for c in mesh.color_attributes},
            "texture_images": [{key: getattr(image, key) for key in ("name", "source", "filepath")}
                               | {"size": list(image.size), "packed": image.packed_file is not None}
                               for image in sorted(bpy.data.images, key=lambda item: item.name)]}


def snapshot_object(job):
    start = perf_counter_ns()
    _, obj, source = input_object(job)
    captured = snapshot(obj, bpy.context.evaluated_depsgraph_get())
    assert len(captured["coords"]) == 28318 and not obj.data.shape_keys
    assert np.array_equal(captured["base"], captured["coords"]), "Evaluated source needs independent base map"
    with (Path(job["out"]) / "NATIVE.npz").open("xb") as handle:
        np.savez_compressed(handle, **captured)
    put(Path(job["out"]) / "NATIVE.json", {"source_unchanged": pin(source)["sha256"] == job["source_sha"],
        "native": pin(Path(job["out"])/"NATIVE.npz"), "digest": {k:digest(v) for k,v in captured.items()},
        "custom_split_normals": bool(obj.data.has_custom_normals), "source": pin(source), "authoring": authored_identity(obj),
        "elapsed_ns": perf_counter_ns()-start})


def load_np(path):
    with np.load(path, allow_pickle=False) as handle:
        return {k:handle[k] for k in handle}


def angle_errors(a, b):
    first = np.asarray(a, dtype=np.float64)
    second = np.asarray(b, dtype=np.float64)
    first /= np.linalg.norm(first, axis=1)[:, None]
    second /= np.linalg.norm(second, axis=1)[:, None]
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(first, second),axis=1), np.sum(first*second,axis=1)))


def quantiles(a):
    if not len(a):
        return None
    return dict(zip(("median","p95","max"), map(float,np.quantile(a,[.50,.95,1.])), strict=True))


def scope(snapshot21, job):
    coords = snapshot21["coords"] @ snapshot21["matrix"][:3,:3].T + snapshot21["matrix"][:3,3]
    front = job["views"]["front"]
    camera = np.asarray(front["matrix"], dtype=float)
    xy = ((coords-camera[:3,3]) @ camera[:3,:2]) * np.array([1.,-1.]) * job["size"]/front["scale"] + job["size"]/2.
    lo = job["model_box"][:2]
    hi = job["model_box"][2:]
    pad = job["scope_halo_px"]
    in_aperture = ((xy >= np.asarray(lo)-pad) & (xy <= np.asarray(hi)+pad)).all(axis=1)
    corners = snapshot21["corners"]
    loop_owner = np.repeat(np.arange(len(snapshot21["slots"])), snapshot21["total"])
    assert len(loop_owner) == len(corners)
    pure_skin_loops = np.isin(snapshot21["slots"][loop_owner], job["skin_slots"])
    foreign_attached = np.zeros(len(coords), bool)
    foreign_attached[corners[~pure_skin_loops]] = True
    index = np.zeros(len(coords), bool)
    index[corners[pure_skin_loops]] = True
    geom = in_aperture & index & ~foreign_attached
    normal = in_aperture[corners] & pure_skin_loops
    return geom, normal


def anchor_state(source, anchor):
    index = anchor["triangle"]
    corners = source["faces"][index]
    loops = source["face_loops"][index]
    weights = np.asarray(anchor["barycentric"], dtype=float)
    actual = weights @ source["coords"][corners]
    world = (source["matrix"][:3,:3] @ actual)+source["matrix"][:3,3]
    normal = weights @ source["normal"][loops]
    return {"point": world.tolist(), "corner_normal": (normal/np.linalg.norm(normal)).tolist(),
            "triangle": index,"polygon":int(source["triangle_polygons"][index]),"vertices":corners.tolist(),
            "loops": loops.tolist(), "all_lid": all(int(i) in anchor["lid_ids"] for i in corners)}


def point_pixels(camera_data, world, size):
    matrix = Matrix(camera_data["matrix"])
    observed = matrix.inverted() @ Vector(world)
    return [size*(.5+observed.x/camera_data["scale"]), size*(.5-observed.y/camera_data["scale"]), float(observed.z)]


def apertures(scene, deps, obj, views, anchors, job, output):
    """Save actual first-hit source polygons around both physically projected native samples."""
    size = job["size"]
    distance = 20.
    territory = {}
    for view, aim in views.items():
        where = {name:point_pixels(aim, anchor["point"], size) for name,anchor in anchors.items()}
        matrix, scale = Matrix(aim["matrix"]), aim["scale"]
        right, up, back = matrix.to_3x3().col[:]
        box = job["analysis_boxes"][view]
        grid = np.full((box[3]-box[1], box[2]-box[0]), -1, dtype=np.int32)
        def trace(x, y):
            origin = matrix.translation + right*((x/size-.5)*scale) + up*((.5-y/size)*scale)
            hit, position, _, poly, owner, _ = scene.ray_cast(deps, origin, -back, distance=distance)
            if not hit:
                return -1, None
            if owner.original != obj:
                return -2, list(position)
            return int(poly), list(position)
        for i, y in enumerate(range(box[1], box[3])):
            for j, x in enumerate(range(box[0], box[2])):
                grid[i,j] = trace(x+.5,y+.5)[0]
        with (output / f"{view}_polygons.npy").open("xb") as handle:
            np.save(handle, grid, allow_pickle=False)
        hits = {}
        for name, position in where.items():
            index, real = trace(*position[:2])
            real_distance = float(np.linalg.norm(np.asarray(real)-anchors[name]["point"])*1000) if real is not None else None
            hits[name] = {"pixel":position[:2], "expected_polygon": anchors[name]["polygon"],"first_polygon":index,
                          "first_point_distance_mm": real_distance,
                          "same_geometric_first_point": index==anchors[name]["polygon"] and
                          real_distance is not None and real_distance <= .002}
        territory[view] = {"hits":hits,"query_box":box,"polygon_grid":pin(output/f"{view}_polygons.npy")}
    return territory


def renderer(job):
    start = perf_counter_ns()
    scene, obj, source = input_object(job)
    output = Path(job["out"])
    read21, read22 = (load_np(job[key]) for key in ("v21", "v22"))
    before = snapshot(obj, bpy.context.evaluated_depsgraph_get())
    assert all(np.array_equal(read21[k],before[k]) for k in before)
    for key in ("corners","start","total","slots","matrix"):
        assert np.array_equal(read21[key],read22[key]), key
    for anchor in job["anchors"].values():
        triangle = anchor["triangle"]
        for key in ("faces", "face_loops", "triangle_polygons"):
            assert np.array_equal(read21[key][triangle], read22[key][triangle]), (triangle, key)
    geo_scope, normal_scope = scope(read21, job)
    xyz = np.copy(read21["base"])
    if job["geometry"] == "v22":
        xyz[geo_scope] = read22["base"][geo_scope]
    field = np.copy(read21["normal"])
    if job["normals"] == "v22":
        field[normal_scope] = read22["normal"][normal_scope]
    appearance = authored_identity(obj)
    if job["controlled"]:
        obj.data.vertices.foreach_set("co", xyz.ravel())
        obj.data.update()
        bpy.context.view_layer.update()
        obj.data.normals_split_custom_set(field.tolist())
        obj.data.update()
        bpy.context.view_layer.update()
    actual = snapshot(obj,bpy.context.evaluated_depsgraph_get())
    assert np.array_equal(actual["coords"],xyz) and np.array_equal(actual["base"],xyz), "Requested geometry not actually evaluated"
    assert all(np.array_equal(actual[k],read21[k]) for k in ("corners","start","total","slots","matrix"))
    for anchor in job["anchors"].values():
        triangle = anchor["triangle"]
        for key in ("faces", "face_loops", "triangle_polygons"):
            assert np.array_equal(actual[key][triangle], read21[key][triangle]), (triangle, key)
    assert authored_identity(obj) == appearance, "Temporary factor changed UV, original materials or stored attributes"
    errors = angle_errors(actual["normal"],field)
    measured = np.linalg.norm(actual["coords"].astype(float)-read21["coords"].astype(float),axis=1)*1000
    assert not np.any((measured>0)& ~geo_scope)
    direct = angle_errors(read21["normal"], read22["normal"])
    after_anchor = {key:anchor_state(actual, anchor) for key,anchor in job["anchors"].items()}
    original_21_anchor = {key:anchor_state(read21, anchor) for key,anchor in job["anchors"].items()}
    original_22_anchor = {key:anchor_state(read22, anchor) for key,anchor in job["anchors"].items()}
    wanted_anchor = {key:anchor_state({**actual,"normal":field}, anchor) for key,anchor in job["anchors"].items()}
    save = loader("actual_048_render", job["render048"])
    studio = loader("actual_048_studio", job["studio048"])
    studio.SIZE = job["size"]
    images, rays = {}, None
    with studio.studio() as (rig, camera):
        rig.collection.objects.link(obj)
        rig.render.engine = "BLENDER_EEVEE"
        if job["need_maps"]:
            t = perf_counter_ns()
            with bpy.context.temp_override(scene=rig,view_layer=rig.view_layers[0]):
                rays = apertures(rig,bpy.context.evaluated_depsgraph_get(),obj,job["views"],after_anchor,job,output)
            ray_time = perf_counter_ns()-t
        else:
            ray_time = 0
        for label, registration in job["views"].items():
            camera.matrix_world = Matrix(registration["matrix"])
            camera.data.ortho_scale = registration["scale"]
            rig.view_layers[0].update()
            assert np.max(np.abs(np.asarray(camera.matrix_world)-np.asarray(registration["matrix"]))) <= 1e-7
            path = output/f"{label}.blender.png"
            study = output/f"{label}.png"
            rig.render.filepath = str(path)
            started = perf_counter_ns()
            bpy.ops.render.render(write_still=True,scene=rig.name)
            elapsed = perf_counter_ns()-started
            save.sanitize_png(path,study)
            images[label] = {"original_resolution": [studio.SIZE,studio.SIZE],
                             "png":pin(study), "render_ns":elapsed, "camera":registration}
    final = snapshot(obj,bpy.context.evaluated_depsgraph_get())
    assert all(np.array_equal(val,final[key]) for key,val in actual.items())
    assert authored_identity(obj) == appearance and pin(source)["sha256"] == job["source_sha"]
    with (output / "EVALUATED.npz").open("xb") as handle:
        np.savez_compressed(handle, coords=actual["coords"], normal=actual["normal"], wanted=field, scope=geo_scope,
                            normal_scope=normal_scope, angles_error_deg=errors)
    put(output / "ACTUAL.json", {"geometry":job["geometry"],"normal_field":job["normals"],"using_explicit_corner_controls":job["controlled"],
        "captured_eval":pin(output/"EVALUATED.npz"),"input":pin(source),"authored_source_held":appearance,
        "loop_field_angle_residual_deg":quantiles(errors), "normal_scope_residual_deg":quantiles(errors[normal_scope]),
        "original_v21_v22_corner_angle_delta_in_scope_deg":quantiles(direct[normal_scope]),
        "points_with_coord_changes":int(np.count_nonzero(measured)), "max_coord_change_mm":float(measured.max()),
        "global_native_triangle_order_preserved": bool(np.array_equal(actual["faces"],read21["faces"])),
        "explicit_allowed_geometry_vertices":int(geo_scope.sum()), "explicit_allowed_diagnostic_corner_loops":int(normal_scope.sum()),
        "anchors":{"v21":original_21_anchor,"v22":original_22_anchor,"actual":after_anchor,"requested":wanted_anchor},
        "actual_scope_converged":True,"save_operations":0,"images":images,"rays":rays,"native_raycast_ns":ray_time,
        "worker_wall_ns":perf_counter_ns()-start})


if __name__ == "__main__":
    job = open_json(sys.argv[sys.argv.index("--")+1])
    (snapshot_object if job["stage"] == "snapshot" else renderer)(job)
