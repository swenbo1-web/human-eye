"""Cold private Blender measurement of current Wind geometry and appearance factors."""

from contextlib import contextmanager
import importlib
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import types

import bpy
from mathutils import Matrix, Vector
import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_reference_guided_transition_068" / "appearance"))
from native_appearance068 import array, authored_identity, digest, pin, put, snapshot


def raw_normals(mesh):
    attr = mesh.attributes.get("custom_normal")
    assert attr is not None and attr.domain == "CORNER" and attr.data_type == "INT16_2D"
    return array(attr.data, "value", 2, np.int32)


def normal_restore(obj, old):
    mesh = obj.data
    attr = mesh.attributes.new("custom_normal", "INT16_2D", "CORNER")
    assert attr.name == "custom_normal"
    attr.data.foreach_set("value", old.ravel())
    mesh.update()
    bpy.context.view_layer.update()


def scene_state(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    state = snapshot(obj, graph)
    mesh = obj.data
    keys = [] if not mesh.shape_keys else [(k.name, k.value, digest(array(k.data,"co",3,np.float32)))
                                             for k in mesh.shape_keys.key_blocks]
    return {"arrays": {key: digest(value) for key, value in state.items()},
            "authored": authored_identity(obj), "keys": keys,
            "hard": digest(array(mesh.edges,"use_edge_sharp",1,np.bool_)),
            "outline": digest(array(mesh.polygons,"use_smooth",1,np.bool_))}


def shading_controls(obj):
    materials = []
    for idx, mat in enumerate(obj.data.materials):
        if not mat or not mat.node_tree:
            materials.append({"slot":idx,"name":None if mat is None else mat.name})
            continue
        tree = mat.node_tree
        alphas = []
        for node in tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                alpha = node.inputs.get("Alpha")
                alphas.append({"node":node.name,"stored_alpha":float(alpha.default_value),"sources":[
                    (wire.from_node.bl_idname,wire.from_node.name,wire.from_socket.name) for wire in alpha.links]})
        materials.append({"slot":idx,"name":material_name(mat), "render_method":mat.surface_render_method,
                          "principled_alpha":alphas,
                          "image_nodes":[{"node":n.name,"image":n.image.name if n.image else None}
                                         for n in tree.nodes if n.type=="TEX_IMAGE"],
                          "transparent_shader_count":sum(n.type=="BSDF_TRANSPARENT" for n in tree.nodes)})
    return materials


def material_name(mat):
    return mat.name_full


def lamp_fields(scene):
    return {o.name: {"location":list(o.location), "rotation_euler":list(o.rotation_euler),
                     "energy":float(o.data.energy),
                     "color":list(o.data.color), "shape":o.data.shape, "size":float(o.data.size)}
            for o in scene.objects if o.type=="LIGHT"}


@contextmanager
def factor_field(obj, name, old_raw):
    if name == "no_custom_normal":
        obj.data.attributes.remove(obj.data.attributes["custom_normal"])
        obj.data.update()
        bpy.context.view_layer.update()
        try:
            assert not obj.data.has_custom_normals
            yield
        finally:
            normal_restore(obj, old_raw)
    elif name == "uniform_material":
        mats = list(obj.data.materials)
        clean = bpy.data.materials.new("071 read-only uniform opaque material")
        clean.use_nodes = True
        shader = next(n for n in clean.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Base Color"].default_value = (.5,.5,.5,1)
        shader.inputs["Roughness"].default_value = .65
        for j in range(len(mats)):
            obj.data.materials[j] = clean
        bpy.context.view_layer.update()
        try:
            assert all(m == clean for m in obj.data.materials)
            yield
        finally:
            for j, original in enumerate(mats):
                obj.data.materials[j] = original
            bpy.context.view_layer.update()
            bpy.data.materials.remove(clean)
    else:
        yield


def block_rays(scene, camera_data, obj, bounds, optical_depth_mm, mm_per_unit):
    matrix = Matrix(camera_data["world_camera"])
    size, _ = camera_data["full_resolution"]
    scale = camera_data["scale"]
    right, up, back = matrix.to_3x3().col[:]
    x0, y0, x1, y1 = bounds
    shape = (y1-y0,x1-x0)
    polygon = np.full(shape,-1,np.int32)
    behind_polygon = np.full(shape,-1,np.int32)
    material = np.full(shape,-1,np.int8)
    behind_material = np.full(shape,-1,np.int8)
    point = np.full((*shape,3),np.nan,np.float64)
    normal = np.full((*shape,3),np.nan,np.float32)
    gap_mm = np.full(shape,np.nan,np.float32)
    with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
        graph = bpy.context.evaluated_depsgraph_get()
        slots = array(obj.evaluated_get(graph).data.polygons,"material_index",1,np.int32)
        epsilon = .003 / mm_per_unit
        for row, y in enumerate(range(y0,y1)):
            for col, x in enumerate(range(x0,x1)):
                pos = matrix.translation + right*((x+.5)/size-.5)*scale + up*(.5-(y+.5)/size)*scale
                hit, where, direction, index, source, _ = scene.ray_cast(graph,pos,-back,distance=8.)
                if not hit:
                    continue
                original_source = source.original
                polygon[row,col] = index if original_source==obj else -2
                point[row,col] = where
                normal[row,col] = direction
                if original_source==obj:
                    material[row,col] = slots[index]
                hit2, second, _, index2, source2, _ = scene.ray_cast(
                    graph,where-back*epsilon,-back,distance=optical_depth_mm/mm_per_unit)
                if hit2:
                    same = source2.original==obj
                    behind_polygon[row,col] = index2 if same else -2
                    behind_material[row,col] = slots[index2] if same else -1
                    gap_mm[row,col] = (second-where).length*mm_per_unit
    return {"polygon":polygon,"material":material,"point":point,"normal":normal,
            "behind_polygon":behind_polygon,"behind_material":behind_material,"gap_mm":gap_mm}


def reread_witnesses(job, approved, source, obj, meshes, visual):
    source_record = job["witness_evidence"]
    assert pin(source_record["path"]) == source_record
    evidence = json.loads(Path(source_record["path"]).read_bytes())
    candidates = evidence["front_source_witness_candidates"]
    native = snapshot(obj, bpy.context.evaluated_depsgraph_get())
    scale_mm = approved["units_m"] * 1000
    for row in candidates:
        triangle = row["triangle"]
        assert native["faces"][triangle].tolist() == row["vertices"]
        assert int(native["triangle_polygons"][triangle]) == row["polygon"]
        assert int(native["slots"][row["polygon"]]) == row["material"]
        verts = native["coords"][row["vertices"]] @ native["matrix"][:3,:3].T + native["matrix"][:3,3]
        assert np.allclose(np.asarray(row["barycentric"]) @ verts,row["world"],rtol=0,atol=1e-12)
    records = [{"point":row, "views":{}} for row in candidates]
    assert len(records) <= job["max_witness_groups"]
    with visual._studio(job["optics"], source, meshes) as (rig, camera):
        for view, role in job["roles"].items():
            size = job["optics"]["size"]
            actual = visual._set_camera(rig, camera, job["optics"]["views"][role], size)
            assert {key:actual[key] for key in approved["cameras"][view]} == approved["cameras"][view]
            matrix = Matrix(actual["world_camera"])
            right, up, back = matrix.to_3x3().col[:]
            with bpy.context.temp_override(scene=rig,view_layer=rig.view_layers[0]):
                graph = bpy.context.evaluated_depsgraph_get()
                for record in records:
                    row = record["point"]
                    p = Vector(row["world"])
                    perpendicular = p - matrix.translation
                    x, y = perpendicular.dot(right), perpendicular.dot(up)
                    start = matrix.translation + right*x + up*y
                    hit, where, _, polygon, owner, _ = rig.ray_cast(graph,start,-back,distance=8.)
                    is_subject = hit and owner.original == obj
                    offset = scale_mm * (where-p).length if hit else None
                    record["views"][view] = {"image_edge_coordinates":[size*(.5+x/actual["scale"]),
                                                                       size*(.5-y/actual["scale"])],
                                             "first_object":owner.original.name if hit else None,
                                             "first_polygon":polygon if hit else None,
                                             "first_material":int(native["slots"][polygon]) if is_subject else None,
                                             "distance_from_source_point_mm":offset,
                                             "first_hit_same_material_point":
                                                 bool(is_subject and polygon == row["polygon"] and offset <= .008)}
    return {"witness_evidence":source_record, "records":records, "saved_blend_files":0}


def main():
    job_path = Path(sys.argv[sys.argv.index("--")+1])
    job = json.loads(job_path.read_bytes())
    folder = job_path.parent
    begun = perf_counter_ns()
    runtime_source = pin(bpy.data.filepath)
    assert runtime_source["sha256"]==job["source"]["sha256"]
    assert pin(job["approved"]["path"])==job["approved"]
    approved = json.loads(Path(job["approved"]["path"]).read_bytes())
    assert pin(job["renderer"]["path"])==job["renderer"]
    package = types.ModuleType("_wind071_renderer")
    package.__path__ = [str(Path(job["renderer"]["path"]).parent)]
    sys.modules[package.__name__] = package
    visual = importlib.import_module(package.__name__+".local_refine_visual")
    scene = bpy.context.scene
    obj = scene.objects[approved["object_name"]]
    assert [scene.frame_current,scene.frame_subframe]==approved["frame"]
    assert scene.unit_settings.scale_length==approved["units_m"]
    if obj.mode != "OBJECT":
        assert bpy.context.view_layer.objects.active==obj
        bpy.ops.object.mode_set(mode="OBJECT")
    meshes, _, _ = visual.context(scene,obj,"wind071_fixed_scene_read")
    old_raw = raw_normals(obj.data)
    before = scene_state(obj)
    factor = job["factor"]
    if factor == "witness":
        evidence = reread_witnesses(job, approved, scene, obj, meshes, visual)
        assert scene_state(obj) == before and pin(bpy.data.filepath) == runtime_source
        put(folder/"ACTUAL.json",evidence | {"native_restored_exact": True,
                                            "seconds":(perf_counter_ns()-begun)/1e9})
        return
    control_metadata = shading_controls(obj)
    cameras, images, rays = {}, {}, {}
    if factor == "baseline":
        frozen_native = snapshot(obj,bpy.context.evaluated_depsgraph_get())
        with (folder/"NATIVE.npz").open("xb") as f:
            np.savez_compressed(f,**frozen_native)
    with factor_field(obj,factor,old_raw):
        during = scene_state(obj)
        for key,value in before["arrays"].items():
            if key!="normal":
                assert during["arrays"][key]==value
        assert during["keys"]==before["keys"] and during["hard"]==before["hard"] and during["outline"]==before["outline"]
        assert (during["arrays"]["normal"]!=before["arrays"]["normal"]) == (factor=="no_custom_normal")
        assert (during["authored"]==before["authored"]) == (factor!="uniform_material")
        with visual._studio(job["optics"],scene,meshes) as (rig, camera):
            lights_before=lamp_fields(rig)
            if factor=="light_shift":
                key, = [o for o in rig.objects if o.type=="LIGHT" and o.name.endswith(" key")]
                assert key.parent is None and not key.constraints
                aim = Vector(job["optics"]["views"]["front"]["target"])
                key.location += Vector(job["lighting_only"]["key_translation_world"])
                key.rotation_euler = (aim-key.location).to_track_quat("-Z","Y").to_euler()
                rig.view_layers[0].update()
            lights_after=lamp_fields(rig)
            light_keys = sorted(name for name in lights_before if lights_before[name]!=lights_after[name])
            assert len(light_keys)==int(factor=="light_shift")
            for name, role in (job["roles"]|{"portrait":"portrait"}).items():
                if factor not in ("baseline","repeat") and role=="portrait":
                    continue
                size = job["optics"]["size"]
                cameras[name]=visual._set_camera(rig,camera,job["optics"]["views"][role],size)
                if name in approved["cameras"]:
                    assert {k:cameras[name][k] for k in approved["cameras"][name]}==approved["cameras"][name]
                frame_path=folder/f"{name}.png"
                rig.render.filepath=str(frame_path)
                start=perf_counter_ns()
                assert bpy.ops.render.render(write_still=True, scene=rig.name)=={"FINISHED"}
                images[name]={"png":pin(frame_path),"render_ns":perf_counter_ns()-start}
                if factor=="baseline" and name in job["windows"]:
                    rays[name]={}
                    for area, box in job["windows"][name].items():
                        path=folder/f"{name}_{area}_rays.npz"
                        clock=perf_counter_ns()
                        traced=block_rays(rig,cameras[name],obj,box,job["secondary_layer_mm"],1000*approved["units_m"])
                        with path.open("xb") as handle:
                            np.savez_compressed(handle,**traced)
                        rays[name][area]={"capture":pin(path),"wall_ns":perf_counter_ns()-clock,"box":box}
    assert np.array_equal(raw_normals(obj.data),old_raw)
    assert scene_state(obj)==before
    assert pin(bpy.data.filepath)==runtime_source
    put(folder/"ACTUAL.json",{"factor":factor,"camera":cameras,"images":images,"rays":rays,
         "native":pin(folder/"NATIVE.npz") if factor=="baseline" else None,
         "material_snapshot":control_metadata,"before":before,"during":during,
         "studio_light_change":light_keys,"studio_lights_before":lights_before,"studio_lights_during":lights_after,
         "native_restored_exact":True,"authored_rows_restored_exact":True,"saved_blend_files":0,
         "seconds":(perf_counter_ns()-begun)/1e9})


if __name__=="__main__":
    main()
