"""Blender-only qualification. No edits to the supplied files or live Blender."""
import json
from pathlib import Path
import sys
import time
import types
import hashlib

import bpy
import numpy as np
from mathutils import Matrix

sys.dont_write_bytecode=True
work=Path(sys.argv[sys.argv.index("--")+1])
sys.path.insert(0,str(work/"src"))
# Import Blender-side modules without launching the desktop facade and its Pillow runtime.
package=types.ModuleType("human_eye_plugin")
package.__path__=[str(work/"src/human_eye_plugin")]
sys.modules["human_eye_plugin"]=package
from human_eye_plugin import local_refine_appearance_surface as surface
from human_eye_plugin import local_refine_colour_footprint as support
from human_eye_plugin import local_refine_native as native


def check_refusal(fn):
    try:
        fn()
    except native.RefineRefused as err:
        return str(err)
    raise AssertionError("Unexpectedly qualified on the frozen implementation")


def run():
    cfg=json.loads((work/"job.json").read_bytes())
    bpy.ops.wm.open_mainfile(filepath=cfg["scene"])
    scene=bpy.context.scene
    obj=scene.objects["Registered surface"]
    mesh=obj.data
    data=np.load(work/"input.npz",allow_pickle=False)
    faces=surface.column(mesh.polygons,"vertices",3,np.int32)
    assert np.array_equal(faces,data["faces"])
    points=surface.column(mesh.vertices,"co",3,np.float32)
    matrix=np.array(obj.matrix_world)
    world=points.astype(float)@matrix[:3,:3].T + matrix[:3,3]
    assert np.max(np.abs(world-data["world"]))<2.e-8
    assert not mesh.uv_layers
    uv=mesh.uv_layers.new(name="Source")
    uv.uv.foreach_set("vector",data["uv"].ravel())
    uv.active_render=True
    mesh.update()
    bpy.context.view_layer.update()
    coords=surface.column(uv.uv,"vector",2,np.float32)
    assert np.array_equal(coords,data["uv"].reshape(-1,2))
    frame=check_refusal(lambda:surface.surface(obj,uv.name))
    image=bpy.data.images.load(str(work/"face.jpg"),check_existing=False)
    assert tuple(image.size)==(4096,4096)
    original=check_refusal(lambda:surface.pixels(image))
    # Read the JPEG via Blender in order to compare the entire raster to a lossless copy.
    a=np.empty(4096*4096*4,dtype=np.float32)
    image.pixels.foreach_get(a)
    np.multiply(a,255,out=a)
    np.rint(a,out=a)
    encoded=a.reshape(4096,4096,4).astype(np.uint8)
    del a
    assert np.all(encoded[:,:,3]==255)
    from human_eye_plugin.local_refine_appearance_edit import _write_png
    _write_png(work/"decoded.png",encoded)
    rgba=hashlib.sha256(encoded[::-1,:,:3].tobytes()).hexdigest()
    del encoded
    cam={role:surface.Camera(conf) for role,conf in cfg["views"].items()}
    current=dict(world=matrix,points=points,faces=faces,loops=np.arange(900000).reshape(-1,3),uv=coords,
                 world_points=world,materials=surface.column(mesh.polygons,"material_index",1,np.int32).ravel())
    assert np.all(current["materials"]==0)
    mask=np.zeros((4096,4096),dtype=bool)
    for x,y in cfg["texels"]:
        mask[4095-y,x]=True
    lo,hi=cfg["box"][:2],cfg["box"][2:]
    baseline=support.selection(current,mask,range(len(faces)),cfg["permission"],cam,"front",lo,hi)
    assert not baseline["complete"]
    # Offline calibration using the original exact clipper on pre-indexed candidate pairs.
    # No product flags, budgets, launcher, or thresholds are patched.
    uv_guard=(support._UV_GUARD*4096,)*2
    subject=("object",obj.name_full)
    snap=native.capture_contact()
    assert set(snap["meshes"])=={subject}
    full=snap["meshes"][subject]
    assert np.array_equal(full["triangles"],faces)
    model=support.contact._World({"subject":full})
    cameras={k:support._Camera(c) for k,c in cam.items()}
    pieces={}
    inset=1.e6
    for x,y,face in cfg["pairs"]:
        triangle=[support._rational(row) for row in coords[current["loops"][face]]*4096]
        poly=support._face_weights(triangle,x,4095-y,uv_guard)
        if not poly:
            continue
        assert face in cfg["permission"]
        piece,_,failure=support._usage(face,poly,cameras,"front",support._rational(lo),
                                       support._rational(hi),True,model,support.Q(2))
        assert not failure, failure
        px=cam["front"].pixels(np.array(piece["world_exact"],dtype=float))
        inset=min(inset,float((px-lo).min()),float((hi-px).min()))
        pieces.setdefault((x,y),[]).append(piece)
    assert set(pieces)==set(map(tuple,cfg["texels"]))
    t=time.perf_counter()
    visibility=support.check_visibility(snap,subject,pieces,cam,native.POSITION_TOLERANCE_M)
    elapsed=time.perf_counter()-t
    assert visibility["complete"],visibility
    graph=bpy.context.evaluated_depsgraph_get()
    probes=0
    failures=[]
    owners=set()
    for x,y in sorted(visibility["clear"]):
        accepted=True
        for part in pieces[x,y]:
            for role,camera in cam.items():
                probes+=1
                hit=surface.at_pixel(scene,graph,camera,part["pixels"][role],obj,current,0)
                ok=hit["status"]=="registered_skin"
                address=np.floor(np.array(hit["uv"])*4096).astype(int) if ok else None
                observed=[int(address[0]),4095-int(address[1])] if ok else None
                delta=float(np.linalg.norm(np.array(hit["position_world"])-part["ray_world"])) if ok else None
                if (not ok or hit["source_polygon"]!=part["face"]
                    or delta>native.POSITION_TOLERANCE_M or observed!=[x,y]):
                    failures.append(dict(target=[x,y], face=part["face"], view=role, status=hit["status"],
                                         observed_face=hit.get("source_polygon"), observed=observed, delta_m=delta))
                    accepted=False
        if accepted:
            owners.update(p["face"] for p in pieces[x,y])
    # A direct colour diagnostic gives another independent view of the source UV orientation.
    mat=bpy.data.materials.new("UV validation")
    mat.use_nodes=True
    obj.data.materials[0]=mat
    nodes=mat.node_tree.nodes
    nodes.clear()
    links=mat.node_tree.links
    uvnode=nodes.new("ShaderNodeUVMap")
    uvnode.uv_map=uv.name
    tex=nodes.new("ShaderNodeTexImage")
    tex.image=image
    tex.interpolation="Closest"
    tex.extension="CLIP"
    emit=nodes.new("ShaderNodeEmission")
    out=nodes.new("ShaderNodeOutputMaterial")
    links.new(uvnode.outputs["UV"],tex.inputs["Vector"])
    links.new(tex.outputs["Color"],emit.inputs["Color"])
    links.new(emit.outputs[0],out.inputs["Surface"])
    scene.render.engine="CYCLES"
    scene.cycles.samples=2
    scene.cycles.use_denoising=False
    scene.cycles.max_bounces=0
    scene.view_settings.view_transform="Standard"
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    scene.render.resolution_x=scene.render.resolution_y=720
    scene.render.resolution_percentage=100
    for name,config in cfg["views"].items():
        camera=bpy.data.cameras.new("Check")
        objcam=bpy.data.objects.new("Check",camera)
        scene.collection.objects.link(objcam)
        objcam.matrix_world=Matrix(config["world_camera"])
        camera.type="ORTHO"
        camera.ortho_scale=config["scale"]
        camera.clip_start=.001
        scene.camera=objcam
        scene.render.filepath=str(work/(name+".png"))
        bpy.ops.render.render(write_still=True)
    result=dict(baseline_module_refusals=[frame,original,baseline["reason"]],
                blender=bpy.app.version_string,decoded_sha256=rgba,rgba_png_bytes=(work/"decoded.png").stat().st_size,
                clipped_pieces=sum(map(len,pieces.values())),minimum_photo_inset=inset,
                visibility=visibility["views"],visibility_rejected=len(visibility["rejected"]),
                complete_texel_visibility=len(visibility["clear"]),inner_rays=probes,failed_rays=failures,
                passed_both=len(visibility["clear"])-len({tuple(x["target"]) for x in failures}),
                candidate_faces=sorted(owners),visibility_seconds=elapsed)
    (work/"scene.json").write_text(json.dumps(result))


run()
