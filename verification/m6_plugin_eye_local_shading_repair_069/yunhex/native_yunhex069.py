"""Read the actual isolated Yunhex mesh and two fixed camera renderings."""
import hashlib
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np


def column(items, name, width, dtype):
    values = np.empty((len(items), width), dtype=dtype)
    items.foreach_get(name, values.ravel())
    return values if width > 1 else values[:, 0]


def encoded(mesh):
    attribute = mesh.attributes.get("custom_normal")
    if not attribute:
        return np.empty((0, 2), dtype=np.int16)
    prop, = [name for name in ("value", "vector") if name in attribute.data[0].bl_rna.properties]
    return np.asarray([getattr(row, prop)[:] for row in attribute.data], dtype=np.int16)


def evaluated(obj, deps):
    evaluated_obj = obj.evaluated_get(deps)
    mesh = evaluated_obj.data
    mesh.calc_loop_triangles()
    local = column(mesh.vertices, "co", 3, np.float32)
    matrix = np.asarray(evaluated_obj.matrix_world, dtype=np.float64)
    n = column(mesh.corner_normals, "vector", 3, np.float32)
    loop_vertices = column(mesh.loops, "vertex_index", 1, np.int32)
    polygons = np.asarray([(face.loop_start,face.loop_total,face.material_index,face.use_smooth)
                           for face in mesh.polygons], dtype=np.int32)
    arrays = {"local": local, "source_local": column(obj.data.vertices, "co", 3, np.float32),
              "world": local.astype(float) @ matrix[:3,:3].T + matrix[:3,3],
              "matrix_world": matrix, "polys": polygons, "loops": loop_vertices,
              "triangles": column(mesh.loop_triangles, "vertices", 3, np.int32),
              "polygon_ids": column(mesh.loop_triangles, "polygon_index", 1, np.int32),
              "triangle_loops": column(mesh.loop_triangles, "loops", 3, np.int32),
              "normal": n, "raw": encoded(mesh), "base_raw": encoded(obj.data),
              "edges": column(mesh.edges, "vertices", 2, np.int32),
              "sharp": column(mesh.edges, "use_edge_sharp", 1, np.bool_)}
    arrays.update({f"uv_{i}":column(layer.uv,"vector",2,np.float32) for i, layer in enumerate(mesh.uv_layers)})
    if obj.data.shape_keys:
        for i, item in enumerate(obj.data.shape_keys.key_blocks):
            arrays[f"key_{i}"] = column(item.data, "co", 3, np.float32)
    return arrays


def outward_ray(scene, deps, point, forward):
    arrive = Vector(point)
    success, hit, _normal, poly, obj, _ = scene.ray_cast(deps, arrive - forward * .6, forward, distance=.601)
    return {"object": obj.name if success else None, "polygon": int(poly) if success else None,
            "distance_mm": (hit-arrive).length*1000 if success else None}


def visible_patch(arrays, scene, deps, loops, cams):
    rows = []
    polys = arrays["polys"]
    for loop in loops:
        polygon = int(np.searchsorted(polys[:,0], loop, side="right") - 1)
        _, _, material, smooth = polys[polygon]
        triangle_ids = np.flatnonzero(np.any(arrays["triangle_loops"] == loop, axis=1))
        triangle = int(triangle_ids[0])
        assert arrays["polygon_ids"][triangle] == polygon
        ids = arrays["triangles"][triangle]
        corner_world = arrays["world"][arrays["loops"][loop]]
        point = .72 * corner_world + .28 * arrays["world"][ids].mean(axis=0)
        views = {}
        for role, camera in cams.items():
            forward = camera.matrix_world.to_3x3() @ Vector((0,0,-1))
            views[role] = outward_ray(scene, deps, point, forward)
        rows.append({"loop":loop,"vertex":int(arrays["loops"][loop]),"polygon":polygon,"sample_triangle":triangle,
                     "material_index":int(material),"smooth":bool(smooth),"world":point.tolist(),
                     "views":views})
    return rows


def ray_map(scene, deps, camera, box, size):
    x0,y0,x1,y1 = box
    inverse=(camera.calc_matrix_camera(deps,x=size,y=size) @ camera.matrix_world.inverted()).inverted()
    forward=camera.matrix_world.to_3x3() @ Vector((0,0,-1))
    rows = np.full((y1-y0,x1-x0),-1,dtype=np.int32)
    depth = np.full(rows.shape,np.nan,dtype=np.float64)
    for yi,y in enumerate(range(y0,y1)):
        for xi,x in enumerate(range(x0,x1)):
            p=inverse@Vector((2*(x+.5)/size-1,1-2*(y+.5)/size,-1,1))
            origin=p.xyz/p.w
            ok, point, _, polygon, item, _ = scene.ray_cast(deps,origin,forward)
            if ok and item.name=="Subject":
                rows[yi,xi]=polygon
                depth[yi,xi]=(point-origin).dot(forward)
            elif ok:
                rows[yi,xi]=-2
    return rows, depth


def pin(path):
    with path.open("rb") as data:
        return {"path":str(path),"sha256":hashlib.file_digest(data,"sha256").hexdigest(),"bytes":path.stat().st_size}


def save_json(path, value):
    with path.open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")


def apply_transient_probe(obj, spec, deps):
    before = evaluated(obj,deps)
    allowed = np.asarray(spec["allowed_loops"],dtype=int)
    target = before["normal"].copy()
    target[allowed] = [item["normal"] for item in spec["guide"]]
    donor = obj.data.copy()
    try:
        donor.normals_split_custom_set(target.tolist())
        sample = encoded(donor)
    finally:
        bpy.data.meshes.remove(donor)
    attr = obj.data.attributes["custom_normal"]
    prop, = [name for name in ("value","vector") if name in attr.data[0].bl_rna.properties]
    for row in allowed:
        setattr(attr.data[row],prop,tuple(int(v) for v in sample[row]))
    obj.data.update()
    obj.update_tag(refresh={"DATA"})
    bpy.context.view_layer.update()
    after=evaluated(obj,deps)
    fixed = np.ones(len(sample),dtype=bool)
    fixed[allowed] = False
    exact = {k:np.array_equal(before[k],after[k]) for k in before if k not in {"normal","raw","base_raw"}}
    angular = np.degrees(np.arctan2(np.linalg.norm(np.cross(after["normal"][allowed],target[allowed]),axis=1),
                                    np.einsum("ij,ij->i",after["normal"][allowed],target[allowed])))
    return {"all_geometry_unchanged":all(exact.values()),
            "source_encoding_outside_unchanged":np.array_equal(after["base_raw"][fixed],before["base_raw"][fixed]),
            "evaluated_normals_outside_unchanged":np.array_equal(after["normal"][fixed],before["normal"][fixed]),
            "changed_rows_actual":int(np.count_nonzero(np.any(after["base_raw"]!=before["base_raw"],axis=1))),
            "max_direction_error_from_approved_deg":float(angular.max()),
            "write_policy":"Temporary in-memory optical control in independent background process. No .blend was written."}


def evaluate_toggle(obj, name, root):
    modifier=obj.modifiers.get(name)
    if modifier is None or modifier.type!="NODES" or not modifier.show_viewport or not modifier.show_render:
        raise ValueError("The actual delivery must start with the native local shading modifier active.")
    reads={}
    for label,enabled in (("enabled",True),("disabled",False),("restored",True)):
        modifier.show_viewport=enabled
        modifier.show_render=enabled
        bpy.context.view_layer.update()
        deps=bpy.context.evaluated_depsgraph_get()
        values=evaluated(obj,deps)
        leaf=root/(label.upper()+".npz")
        np.savez_compressed(leaf,**values)
        reads[label]={"native":pin(leaf),"value":enabled}
    return reads


def receipt(args):
    start = perf_counter_ns()
    root = Path(args["output"])
    native = Path(bpy.data.filepath)
    assert native.is_file() and root.is_dir()
    scene = bpy.context.scene
    obj = scene.objects["Subject"]
    deps = bpy.context.evaluated_depsgraph_get()
    pilot = apply_transient_probe(obj,args["temporary_control"],deps) if "temporary_control" in args else None
    arrays = evaluated(obj, deps)
    np.savez_compressed(root/"NATIVE.npz",**arrays)
    cameras = dict(front=scene.objects["Camera 01"],oblique=scene.objects["Camera 02"])
    result = {"source":pin(native),"scene_frame":[scene.frame_current,scene.frame_subframe],
              "source_size":[len(arrays["local"]),len(arrays["loops"])],"pid":os.getpid(),"blender_version":bpy.app.version_string,
              "states":{"materials":[mat.name for mat in obj.data.materials],
                        "packed_images":[{"name":im.name,"paths":[item.filepath for item in im.packed_files],
                                           "sha":[hashlib.sha256(item.packed_file.data).hexdigest() for item in im.packed_files]}
                                          for im in bpy.data.images if im.packed_files],
                        "modifiers":[{"name":mod.name,"type":mod.type,"viewport":mod.show_viewport,"render":mod.show_render}
                                     for mod in obj.modifiers],
                        "scene_lighting":{o.name:{"energy":o.data.energy,"type":o.data.type,"world":[list(x) for x in o.matrix_world]}
                                          for o in scene.objects if o.type=="LIGHT"}},
              "views":{}, "native":pin(root/"NATIVE.npz")}
    if pilot is not None:
        result["temporary_image_control"] = pilot
    if args.get("toggle_modifier"):
        result["independent_toggle"]=evaluate_toggle(obj,args["toggle_modifier"],root)
        deps=bpy.context.evaluated_depsgraph_get()
    if args.get("loops"):
        result["per_loop_visibilities"] = visible_patch(arrays,scene,deps,args["loops"],cameras)
    size = args["size"]
    scene.render.resolution_percentage = 100
    scene.render.resolution_x=scene.render.resolution_y=size
    scene.render.image_settings.file_format="PNG"
    for role, camera in cameras.items():
        tick = perf_counter_ns()
        scene.camera = camera
        bpy.context.view_layer.update()
        box = args["boxes"][role]
        if args.get("rays"):
            faces, depths = ray_map(scene,deps,camera,box,size)
            np.savez_compressed(root/f"{role}_RAYS.npz",faces=faces,depths=depths)
        path = root/f"{role}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        result["views"][role] = {"png":pin(path),"wall_ns":perf_counter_ns()-tick,"box":box,"size":size,
                                 "world_matrix":[list(x) for x in camera.matrix_world],"scale":camera.data.ortho_scale}
    result["wall_ns"] = perf_counter_ns()-start
    save_json(root/"RESULT.json",result)


if __name__=="__main__":
    request = Path(sys.argv[sys.argv.index("--")+1])
    receipt(json.loads(request.read_bytes()))
