"""Private causal controls. This builder is separate from the shared rank inputs."""
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixtures071 import pin, put, verify, read


def vectors(mesh, prop, width=3):
    values = np.empty((len(mesh),width),np.float32)
    mesh.foreach_get(prop,values.ravel())
    return values


def normals(mesh, amplitudes, degrees, bias):
    old = vectors(mesh.corner_normals,"vector").astype(np.float64)
    native_corners = np.empty(len(mesh.loops),dtype=np.int32)
    mesh.loops.foreach_get("vertex_index",native_corners)
    weights = amplitudes[native_corners]
    moved = weights > 0.
    angle = np.radians(degrees)*weights[moved]
    original = old[moved]
    tangent = bias - (original @ bias)[:,None]*original
    tangent /= np.maximum(1e-15,np.linalg.norm(tangent,axis=1,keepdims=True))
    old[moved] = original*np.cos(angle)[:,None] + tangent*np.sin(angle)[:,None]
    mesh.normals_split_custom_set(old.tolist())
    mesh.update()
    return moved


def foreground(scene, front, anchors, margin):
    frame = np.asarray(front["world_camera"])
    right, up, back = frame[:3,:3].T
    u, v, depth = anchors @ right, anchors @ up, anchors @ back
    footprint = ((u.min()-margin,v.min()-margin),(u.max()+margin,v.max()+margin))
    plane = float(depth.max()+.008)
    (x0,y0),(x1,y1) = footprint
    points = [tuple(right*x+up*y+back*plane) for x,y in [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]]
    mesh = bpy.data.meshes.new("Other visible surface")
    mesh.from_pydata(points,[],[(0,1,2,3)])
    mesh.update()
    material = bpy.data.materials.new("Matte layer")
    material.diffuse_color = (.14,.17,.21,1.)
    mesh.materials.append(material)
    scene.collection.objects.link(bpy.data.objects.new("Visible foreground",mesh))
    return {"plane_vertices_world_m":[list(row) for row in points]}


def lamp(scene, front, anchors, energy):
    frame = np.asarray(front["world_camera"])
    focus = Vector(anchors.mean(axis=0))
    back = Vector(frame[:3,2])
    lateral = Vector(frame[:3,0])
    up = Vector(frame[:3,1])
    data = bpy.data.lights.new("Local bounce light","SPOT")
    data.energy, data.spot_size, data.spot_blend = energy,.26,.8
    obj = bpy.data.objects.new("Local bounce light",data)
    scene.collection.objects.link(obj)
    obj.location = focus + .17*back - .027*lateral + .021*up
    obj.rotation_euler = (focus-obj.location).to_track_quat("-Z","Y").to_euler()
    return {"name":obj.name,"watts":energy,"camera_fixed":True}


def main(job):
    directory = Path(job["directory"])
    specs = job["specs"]
    sources = job["source_public"]["case_current"]
    for xy in sources.values():
        verify(xy["asset"])
    damaged, healthy = sources["f02"],sources["f01"]
    bpy.ops.wm.open_mainfile(filepath=damaged["asset"]["path"],load_ui=False)
    posed = vectors(bpy.context.scene.objects[damaged["object_name"]].data.vertices,"co")
    bpy.ops.wm.open_mainfile(filepath=healthy["asset"]["path"],load_ui=False)
    source = bpy.context.scene.objects[healthy["object_name"]]
    base = vectors(source.data.vertices,"co")
    extent = np.linalg.norm(posed-base,axis=1)
    active = extent > 1e-7
    if active.sum() < 16:
        raise ValueError("Independent blind variation needs a verified local geometry field")
    weights = np.where(active,extent/extent.max(),0.)
    anchors = np.asarray([list(source.matrix_world @ Vector(row)) for row in base[active]])
    result, public = {}, {}
    for key,control in specs["cases"].items():
        config = sources[control["load"]]
        bpy.ops.wm.open_mainfile(filepath=config["asset"]["path"],load_ui=False)
        scene = bpy.context.scene
        obj = scene.objects[config["object_name"]]
        detail = {}
        if control["kind"] in {"normal","mixed"}:
            angles = normals(obj.data,weights,specs["shading_rotation_degrees"],np.asarray(specs["shading_bias"]))
            detail["direct_normal_corner_count"] = int(angles.sum())
            with (directory/(key+"_PRIVATE.npz")).open("xb") as handle:
                np.savez_compressed(handle,normal_loop_mask=angles)
        if control["kind"] == "light":
            detail.update(lamp(scene,config["cameras"]["front"],anchors,specs["lamp_watts"]))
        if control["kind"] == "occluded":
            detail.update(foreground(scene,config["cameras"]["front"],anchors,specs["plate_margin_m"]))
        folder = directory/key
        folder.mkdir()
        destination = folder/"scene.blend"
        bpy.context.view_layer.update()
        bpy.ops.wm.save_as_mainfile(filepath=str(destination),compress=True)
        result[key] = {"role":control["kind"],"private_controls":detail,
                       "actual_opened_source":config["asset"]}
        public[key] = {**config,"asset":pin(destination)}
    put(directory/"CONTROL_PRIVATE.json",{"specs":specs,"scoring_only":result})
    put(directory/"CONTROL_PUBLIC.json",{"case_current":public,"source":"one independent Face identity, four withheld causal controls"})


if __name__ == "__main__":
    main(read(sys.argv[sys.argv.index("--")+1]))
