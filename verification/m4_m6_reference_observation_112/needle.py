"""Occlusion control prepared entirely on private derived data in a background host."""
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import arrays, matrix
from stage import SIDES, need, pin, save, verified


def hit(sc, cam, aim):
    graph = bpy.context.evaluated_depsgraph_get()
    axis = -cam.matrix_world.col[2].to_3d().normalized()
    origin = aim - axis*axis.dot(aim-cam.matrix_world.translation)
    found, position, _, face, _, _ = sc.ray_cast(graph, origin, axis, distance=cam.data.clip_end)
    need(found, "probe_miss")
    return face, position


def make(root, spec, request):
    sources, proof, block = {}, {}, None
    for side in SIDES:
        loc = root / side
        loc.mkdir(parents=True, exist_ok=False)
        base = verified(spec["files"][side]["source"])
        bpy.ops.wm.open_mainfile(filepath=str(base), load_ui=False, use_scripts=False)
        sc = bpy.context.scene
        view = spec["sources"][side]["views"]
        o = sc.objects[spec["sources"][side]["object_name"]]
        mesh = o.data
        cams = {k:next(x for x in sc.objects if x.type=="CAMERA" and
                       matrix(x.matrix_world) == row["world_camera"]) for k,row in view.items()}
        f = cams["front"]
        ob = cams["oblique"]
        x, y = request["origin_xy_px"]
        px = f.data.ortho_scale / sc.render.resolution_x

        def aim(u, s):
            return f.matrix_world @ Vector(((x-720)*px+u/1000, (720-y)*px-s/1000, 0))

        before = arrays(o)
        if block is None:
            _, at = hit(sc, f, aim(0.125,4.75))
            block = at + ob.matrix_world.col[2].to_3d().normalized() * 0.004
        center = block.copy()
        if side == "historical":
            center.z -= .012
        # A genuine opaque triangle near the right camera, between the nine
        # probes, wholly off the front strip. Same ordered topology in both files.
        vertices = [v.co[:] for v in mesh.vertices]
        faces = [tuple(p.vertices) for p in mesh.polygons]
        need(all(len(f)==3 for f in faces) and len(mesh.materials)==1,"test_source")
        start = len(vertices)
        inverse = o.matrix_world.inverted()
        for a,b in ((-.100,-.124),(.100,-.124),(0,.152)):
            world = center + Vector((a/1000, b/1000, 0))
            vertices.append((inverse @ world)[:])
        control = bpy.data.meshes.new("Control with internal occluder")
        control.from_pydata(vertices, [], [*faces,(start,start+1,start+2)])
        control.materials.append(mesh.materials[0])
        smooth = [int(p.use_smooth) for p in mesh.polygons]
        for val,p in zip(smooth,control.polygons):
            p.use_smooth = bool(val)
        control.update()
        o.data = mesh = control
        bpy.context.view_layer.update()
        print("Control mesh prepared", side, len(mesh.polygons), flush=True)
        after = arrays(o)
        for k in before:
            need(np.array_equal(before[k],after[k][:len(before[k])]), "original_order_changed_"+k)
        native = loc / "NATIVE.npz"
        np.savez_compressed(native,**after)
        blend = loc / "CONTROL.blend"
        need("FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(blend), copy=True,
                  check_existing=True, compress=True, relative_remap=False), "save_control")
        hits = []
        for s in (4.5,5.,5.5):
            for u in (-.25,0.,.25):
                t, p = hit(sc,f,aim(u,s))
                d, q = hit(sc,ob,p)
                hits.append(dict(u=u,s=s,front=t,oblique=d,gap_m=(p-q).length))
        t, p = hit(sc,f,aim(.125,4.75))
        d, q = hit(sc,ob,p)
        proof[side] = dict(base=pin(base), original_prefix_unchanged=True, probes=hits,
                           added_triangle=len(mesh.polygons)-1, interior=dict(
                               u=.125,s=4.75,front=t,oblique=d,gap_m=(p-q).length))
        views = {}
        for k,cam in cams.items():
            target = loc / (k+".png")
            sc.camera = cam
            sc.render.filepath = str(target)
            need("FINISHED" in bpy.ops.render.render(write_still=True), "control_render")
            record = pin(target)
            identity = hashlib.sha256((pin(blend)["sha256"]+k+record["sha256"]).encode()).hexdigest()
            views[k] = dict(view[k],file=record,image_ref="reference-image:"+identity)
        geometry = hashlib.sha256(b"".join(after[k].tobytes() for k in sorted(after))).hexdigest()
        appearance = hashlib.sha256("".join(v["file"]["sha256"] for v in views.values()).encode()).hexdigest()
        sources[side] = dict(spec["sources"][side], source=pin(blend),native=pin(native),
                             views=views, geometry_sha256=geometry,appearance_sha256=appearance)
        verified(spec["files"][side]["source"])
    save(root/"RAY_CAST.json",proof)
    save(root/"PAIR.json",dict(control="synthetic_foreground_registered_by_m4_only",
                                cases=dict(registered=dict(sources=sources))))


if __name__ == "__main__":
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    root,base,config = map(Path, sys.argv[sys.argv.index("--")+1:])
    make(root,json.loads(base.read_bytes()),json.loads(config.read_bytes())["request"])
