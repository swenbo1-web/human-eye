"""Run inside a disposable Blender. No render or save, no writable user file."""
import hashlib
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage import need, pin, save, verified


def digest(array):
    a = np.ascontiguousarray(array)
    return dict(shape=list(a.shape), dtype=a.dtype.str,
                sha256=hashlib.sha256(a.tobytes()).hexdigest())


def matrix(m):
    return [list(r) for r in m]


def arrays(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    tri = mesh.loop_triangles
    xyz = np.empty(len(mesh.vertices)*3, np.float32)
    mesh.vertices.foreach_get("co", xyz)
    affine = np.array(obj.matrix_world)
    world = xyz.astype("<f8").reshape(-1, 3) @ affine[:3,:3].T + affine[:3,3]
    return {"world": world,
            "triangles": np.asarray([t.vertices[:] for t in tri], "<i4"),
            "polygons": np.asarray([t.polygon_index for t in tri], "<i4"),
            "triangle_loops": np.asarray([t.loops[:] for t in tri], "<i4"),
            "material_slots": np.asarray([t.material_index for t in tri], "<i4")}


def camera_info(o):
    d = o.data
    return dict(name=o.name, world_camera=matrix(o.matrix_world), projection=d.type,
                scale=d.ortho_scale, shift=[d.shift_x, d.shift_y], clip=[d.clip_start, d.clip_end],
                dof=d.dof.use_dof, sensor_fit=d.sensor_fit)


def capture(cfg, out):
    src = cfg["files"]
    blend, npz = (verified(src[k]) for k in ("source", "native"))
    need("FINISHED" in bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False,
                                               use_scripts=False), "open")
    sc, layer = bpy.context.scene, bpy.context.view_layer
    graph = bpy.context.evaluated_depsgraph_get()
    r = sc.render
    obj = sc.objects[cfg["object_name"]]
    ev = obj.evaluated_get(graph)
    a = arrays(ev)
    edges = np.asarray([e.vertices[:] for e in ev.data.edges], "<i4")
    with np.load(npz, allow_pickle=False) as z:
        need(set(z.files) == set(a), "native_keys")
        match = {k: digest(z[k]) == digest(val) for k, val in a.items()}
    view = sc.display.shading
    cameras = [camera_info(o.evaluated_get(graph)) for o in sc.objects if o.type == "CAMERA"]
    compositor = getattr(sc, "compositing_node_group", None)
    sequencer = sc.sequence_editor
    data = dict(schema="m4.reference_capture.v1", pid=os.getpid(), version=bpy.app.version_string,
                probe=pin(Path(__file__)), binary=pin(bpy.app.binary_path),
                source=pin(blend), native=pin(npz), matches=match,
                arrays={k:digest(x) for k,x in a.items()}, edges=digest(edges),
                frame=[sc.frame_current, sc.frame_subframe], units_m=sc.unit_settings.scale_length,
                object_name=obj.name, object_instance=obj.session_uid, mesh_instance=ev.data.session_uid,
                object_matrix=matrix(ev.matrix_world), scene=sc.name,
                rendered_meshes=sorted(o.name for o in sc.objects if o.type=="MESH" and not o.hide_render),
                unexpected=sorted(o.name for o in sc.objects if o.type not in {"MESH","LIGHT","EMPTY","CAMERA"}
                                  and not o.hide_render),
                active_meshes=sorted(o.name for o in layer.objects if o.type=="MESH" and o.visible_get()),
                excluded=sorted(c.name for c in obj.users_collection if c.hide_render),
                instances=sum(int(o.is_instance) for o in graph.object_instances),
                modifiers=[m.type for m in obj.modifiers], animated=bool(obj.animation_data),
                materials=[dict(name=slot.name, rgba=list(slot.material.diffuse_color),
                                cull=slot.material.use_backface_culling) for slot in obj.material_slots],
                view_layers=[x.name for x in sc.view_layers if x.use], active_layer=layer.name,
                override=bool(layer.material_override), cameras=cameras, engine=r.engine,
                resolution=[r.resolution_x, r.resolution_y], percentage=r.resolution_percentage,
                aspect=[r.pixel_aspect_x,r.pixel_aspect_y], cropped=r.use_border or r.use_crop_to_border,
                xray=view.show_xray, backface=view.show_backface_culling,
                sequencer=bool(r.use_sequencer and sequencer and len(sequencer.strips_all)),
                compositor=bool(r.use_compositing and compositor and len(compositor.nodes)),
                film_transparent=r.film_transparent, original_changed=pin(blend) != src["source"],
                geometry_edit_authorized=False, writes=0)
    save(out, data)


if __name__ == "__main__":
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    args = sys.argv[sys.argv.index("--")+1:]
    for cfg, out in json.loads(Path(args[0]).read_bytes()):
        capture(cfg, Path(out))
