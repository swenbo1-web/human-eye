"""Read the real Lee source or exercise an in-memory colour layer on the existing research file."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0,str(HERE.parent/"m6_skin_appearance_layer_094_review"))
from cold import base_input, geometry


def extract(actor, job, work):
    state,tri,uv=geometry(actor)
    pts=np.empty(3*len(actor.data.vertices),np.float32)
    actor.data.vertices.foreach_get("co",pts)
    with np.load(job["archive"],allow_pickle=False) as raw:
        assert np.array_equal(tri,raw["faces"])
        assert np.array_equal(pts.reshape(-1,3),raw["points"])
        assert np.array_equal(raw["world"],np.array(actor.matrix_world))
    world=pts.reshape(-1,3).astype(float) @ np.array(actor.matrix_world)[:3,:3].T + np.array(actor.matrix_world)[:3,3]
    np.savez_compressed(work/"surface.npz",tri=tri,uv=uv,world=world)
    camera=bpy.context.scene.objects["front"]
    assert np.array_equal(np.array(camera.matrix_world),job["camera"]["world_camera"])
    assert camera.data.type=="ORTHO" and camera.data.ortho_scale==job["camera"]["scale"]
    return dict(native=state,filter_size_px=bpy.context.scene.render.filter_size,
                render_engine=bpy.context.scene.render.engine,face_count=len(tri))


def render(actor, job, work):
    scene=bpy.context.scene
    if "max_bounces" in job:
        scene.cycles.max_bounces=job["max_bounces"]
    before=geometry(actor)[0]
    old=job["slot"]
    changed={p.index for p in actor.data.polygons if p.material_index!=old}
    assert changed==set(job["old_owners"])
    owners=set(job["new_owners"])
    assert owners<=changed
    for i in changed-owners:
        actor.data.polygons[i].material_index=old
    slots={actor.data.polygons[i].material_index for i in owners}
    slot,=slots
    layer=base_input(actor.material_slots[slot].material)
    assert layer.type=="MIX_RGB" and layer.inputs[0].default_value==1.
    correction=layer.inputs[2].links[0].from_node
    original=layer.inputs[1].links[0].from_node
    assert original.image is not correction.image and correction.interpolation=="Closest"
    partial=bpy.data.images.load(str(work/"partial.png"),check_existing=False)
    partial.pack()
    correction.image=partial
    shared=scene.objects.get("Independent UV user")
    if shared:
        for screen in shared.material_slots:
            assert base_input(screen.material).image==original.image
    for label,value in (("original",0.),("partial",1.)):
        layer.inputs[0].default_value=value
        bpy.context.view_layer.update()
        for name in job.get("views",("front","oblique")):
            scene.camera=scene.objects[name]
            scene.render.filepath=str(work/f"{label}_{name}.png")
            bpy.ops.render.render(write_still=True)
    assert before==geometry(actor)[0]
    return dict(native_unchanged=True,new_owner_faces=len(owners),
                other_material_user_still_uses_original=bool(shared),
                original_packed=sha256(original.image.packed_file.data).hexdigest(),
                partial_packed=sha256(partial.packed_file.data).hexdigest())


if __name__=="__main__":
    mode,folder=sys.argv[sys.argv.index("--")+1:]
    tmp=Path(folder)
    job=json.loads((tmp/"job.json").read_bytes())
    bpy.ops.wm.open_mainfile(filepath=job["blend"])
    mesh=bpy.context.scene.objects[job["object"]]
    result=(extract if mode=="extract" else render)(mesh,job,tmp)
    (tmp/"scene.json").write_text(json.dumps(result),encoding="utf-8")
