"""Read-only isolated native evidence for a fixed prediction or an actual delivered file.
Only explicitly pinned current and registered photos enter this process. No private target.
"""
import os
import sys
from pathlib import Path
from hashlib import sha256
from fractions import Fraction as Q
from collections import defaultdict
from time import perf_counter
from tempfile import TemporaryDirectory
import json
import bpy
import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_linear_colour_support_104/fixture"))
from context108 import FIX, ROOT, LAST, BASE, PRIOR, pin, save, read, exact, delta, VIEW
from full104 import proof_ray
import footprint102 as fp
import cold102, optics099, prepare094
from cold100 import studio, source_properties, camera_state
from optics099 import (same_render,geometry_asset_summary,base_colour_link,base_image,image_bits,
                       shader_snapshot,read_rgb,write_rgb,set_albedo,picture)

job,output=map(Path,sys.argv[sys.argv.index('--')+1:])
assert output.parent==job.parent and output.parent.parent==FIX and output.name=="OUTPUT"
output.mkdir()
wall=perf_counter()
audit=[]
timings=[]


def take(row,reason):
    path=exact(row)
    assert (path.is_relative_to(ROOT) or path.is_relative_to(BASE/"source") or path.is_relative_to(LAST/"source") or path.is_relative_to(PRIOR/"source")) and "vault" not in path.parts
    audit.append(dict(kind=reason,path=str(path),sha256=row["sha256"]))
    return path


def measured(name,start):
    timings.append(dict(stage=name,elapsed_s=perf_counter()-start))


def snap_digest(a):
    return sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def subject(scene,spec):
    actor=scene.objects[spec["object_name"]]
    names={o.name for o in scene.objects if o.type=='MESH'}
    if spec.get("control")=="shared":
        assert names=={actor.name,"Independent UV user"}
    else:
        assert names=={actor.name}
    assert actor.data.uv_layers.active.name==spec["uv_map"]
    assert not actor.modifiers and not bpy.data.libraries
    for material in actor.data.materials:
        for t in material.node_tree.nodes:
            if t.type=="TEX_IMAGE":
                assert t.interpolation=='Linear' and t.projection=='FLAT' and t.extension=='CLIP'
                assert t.image.colorspace_settings.name=='sRGB' and t.image.packed_file
    return actor


def candidates(request):
    data=request['predictions']
    rows=np.asarray(data,dtype=np.int32)
    assert rows.dtype==np.int32 and rows.ndim==2 and rows.shape[1]==5
    return rows


def visibility(scene,actor,spec,actions,size,box,primary,requested=None):
    mesh=actor.data
    mesh.calc_loop_triangles()
    graph=bpy.context.evaluated_depsgraph_get()
    matrix=np.asarray(actor.matrix_world)
    points=fp.column(mesh.vertices,"co")
    faces=fp.column(mesh.polygons,"vertices")
    assert np.array_equal(faces,fp.column(mesh.loop_triangles,"vertices"))
    uv=fp.column(mesh.uv_layers.active.uv,"vector").astype(float).reshape(-1,3,2)*size
    world=points.astype(float)@matrix[:3,:3].T+matrix[:3,3]
    allowed=set(spec["writable_faces"])-set(spec["protected_faces"])
    cells=[(int(x),int(y)) for x,y in actions[:,:2]]
    assert len(cells)==len(set(cells))
    fp.SIZE=size
    fp.EPS=Q(size,2**20)+Q(1,2)
    pairs=sorted(fp.all_pairs(uv,cells)) if cells else []
    pieces=[]
    owners=defaultdict(set)
    failed=defaultdict(set)
    for i,y,x in pairs:
        polygon=fp.clipping(uv[i],x,y)
        if not polygon:
            continue
        xy=(x,y)
        owners[xy].add(int(i))
        if i not in allowed or mesh.polygons[i].material_index!=spec['material_slot']:
            failed[xy].add("not_authorized")
        fp.EPS=Q(1,2)
        real=fp.clipping(uv[i],x,y)
        fp.EPS=Q(size,2**20)+Q(1,2)
        tri=fp.exact_face(points,matrix,faces[i])
        xyz=[fp.evaluate(tri,b) for b in polygon]
        surface=world[faces[i]]
        normal=np.cross(surface[1]-surface[0],surface[2]-surface[0])
        normal/=np.linalg.norm(normal)
        row=dict(face=int(i),texel_top=[x,size-1-y],xyz=xyz,rays={})
        if not real:
            failed[xy].add("guard_only")
        else:
            bary=tuple(sum(seq)/len(seq) for seq in zip(*real))
            centre=fp.evaluate(tri,bary)
            aim=np.asarray(bary,dtype=float)@uv[i]
            row.update(nominal_barycentric=list(map(str,bary)),centre=list(map(float,centre)))
        for label,cam in spec["views"].items():
            pose=np.asarray(cam["world_camera"])
            eye=scene.objects[label]
            depths=(pose[:3,3]-np.asarray(xyz,float))@pose[:3,2]
            assert np.array_equal(np.asarray(eye.matrix_world),pose) and eye.data.ortho_scale==cam["scale"]
            if normal@pose[:3,2]<=.1 or depths.min()<=eye.data.clip_start+2e-6 or depths.max()>=eye.data.clip_end-2e-6:
                failed[xy].add("not_front_or_outside_clip")
            screen=np.asarray([fp.camera_point(cam,p) for p in xyz])
            if np.any(screen<=0.) or np.any(screen>=cam["full_resolution"]):
                failed[xy].add("outside_camera")
            if label==primary:
                margin=min((screen-[box["x1"],box["y1"]]).min(),([box["x2"],box["y2"]]-screen).min())
                row["margin_px"]=float(margin)
                if margin<2:
                    failed[xy].add("box_edge")
            if real:
                sample=proof_ray(fp,actor,graph,cam,centre,i,surface,uv[i],x,y,True)
                row["rays"][label]=sample
                if sample["reason"]:
                    failed[xy].add(sample["reason"])
                if "uv_bottom" in sample:
                    drift=np.max(abs(aim-sample["uv_bottom"]))/size
                    sample["uv_Linf"]=float(drift)
                    if drift>2**-20:
                        failed[xy].add("uv_drift")
        pieces.append(row)
    coverage={k:fp.continuous(camera,world,points,matrix,faces,pieces) for k,camera in spec['views'].items()}
    for view in coverage.values():
        for event in view['issues']:
            x,y=event['cell']
            failed[(x,size-1-y)].add("continuous_visibility_unverified")
    for piece in pieces:
        piece["xyz"]=[list(map(float,p)) for p in piece["xyz"]]
    for point in cells:
        if not owners[point]:
            failed[point].add("no_material_use")
    allowed_rows=[row for row in actions if tuple(row[:2]) not in failed]
    independently_visible=len(allowed_rows)
    if requested is not None:
        by_address={tuple(p["texel_top_left"]):p["native_faces"] for p in requested}
        assert len(requested)==len(by_address)
        desired={(x,size-1-y):sorted(who) for (x,y),who in by_address.items()}
        assert set(desired)<={tuple(row[:2]) for row in allowed_rows}
        assert all(owners[addr]==set(selected) for addr,selected in desired.items())
        allowed_rows=[row for row in allowed_rows if tuple(row[:2]) in desired]
    admitted=np.asarray(allowed_rows,np.int32).reshape(-1,5)
    assigned=sorted({face for row in admitted for face in owners[tuple(row[:2])]})
    capture={"ordered_proposals":actions.tolist(),"accepted_rows":admitted.tolist(),"assigned_faces":assigned,
        "visible_before_actual_filter":independently_visible,"authoritative_proposed":requested,
        "boxes":len(cells)*len(faces),"pairs":len(pairs),"fragments":len(pieces),"coverage":coverage,
        "authority":[dict(xy_bottom=xy,faces=sorted(owners[xy]),issues=sorted(failed.get(xy,[]))) for xy in sorted(cells)],
        "pieces":pieces}
    save(output/"NATIVE_SUPPORT.json",capture)
    return admitted,assigned


def render(scene,spec,key):
    tick=perf_counter()
    frames=same_render(scene,spec,output,key,VIEW)
    # Store the same combined buffer as scene-linear float32. Do not grade from EXR.
    camera=scene.camera
    assert camera.name==VIEW[-1]
    if spec.get('remote_qa') and key in ('on','off','on_again','off_again'):
        settings=scene.render.image_settings
        old=(settings.file_format,settings.color_mode,settings.color_depth)
        fn=output/(key+"_linear_oblique.exr")
        assert not fn.exists()
        try:
            settings.file_format='OPEN_EXR'
            settings.color_depth='32'
            settings.color_mode='RGB'
            bpy.data.images["Render Result"].save_render(str(fn),scene=scene)
            exr=bpy.data.images.load(str(fn),check_existing=False)
            try:
                w,h=exr.size
                assert [w,h]==spec["views"][VIEW[-1]]["full_resolution"] and exr.is_float
                buffer=np.empty(len(exr.pixels),dtype=np.float32)
                exr.pixels.foreach_get(buffer)
                top=buffer.reshape(h,w,-1)[::-1,:,:3]
                samples={f'{x},{y}':top[y,x].tolist() for x,y in spec['remote_qa']}
                frames[VIEW[-1]]['linear']={"file":pin(fn),"samples":samples,"rgb32":snap_digest(top),
                    "space":exr.colorspace_settings.name,"exr_codec":settings.exr_codec}
            finally:
                bpy.data.images.remove(exr)
        finally:
            settings.file_format,settings.color_mode,settings.color_depth=old
    measured(key,tick)
    return frames


def execute(req):
    source=req["entry"]
    started=perf_counter()
    start_file=take(source['blend'],"source_blend")
    bpy.ops.wm.open_mainfile(filepath=str(start_file),load_ui=False)
    scene=bpy.context.scene
    skin=subject(scene,source)
    slot=source['material_slot']
    material=skin.data.materials[slot]
    original=base_image(material)
    assert image_bits(original)==source["colour_source"]["current"]["packed_sha256"]
    width,height=original.size
    assert width==height
    cold102.set_size(width)
    initial=read_rgb(original)
    baseline=source_properties(skin)
    raw,keys,users=geometry_asset_summary(skin)
    with np.load(take(source["native"],"native_reference"),allow_pickle=False) as registry:
        assert str(registry["texel_interpolation"])=="Linear"
        assert all(np.array_equal(a,registry[key]) for key,a in raw.items())
    camera=camera_state(scene,source)
    lighting=studio(scene)
    shader=shader_snapshot(material)
    assert len([q for q in bpy.data.images if q.packed_file])==1
    assert all(n.type!="MIX_RGB" for n in material.node_tree.nodes)
    assert len(skin.data.materials)==1 and set(raw["materials"].tolist())=={slot}
    identities=[dict(name=im.name,source=im.source,packed_sha256=image_bits(im)) for im in bpy.data.images]
    measured("open_registered_source",started)
    if req.get("delivery"):
        start=perf_counter()
        path=take(req['delivery'],"actual_ordinary_delivery")
        bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
        scene=bpy.context.scene
        skin=subject(scene,source)
        assert studio(scene)==lighting and camera_state(scene,source)==camera
        current,key_actual,user_actual=geometry_asset_summary(skin)
        assert keys==key_actual and users==user_actual
        assert all(np.array_equal(current[k],a) for k,a in raw.items() if k!="materials")
        used=set(current["materials"][raw["materials"]!=current["materials"]].tolist())
        index,=used
        material=skin.data.materials[index]
        assert shader_snapshot(material)==shader==shader_snapshot(skin.data.materials[slot])
        layer=base_colour_link(material)
        assert layer.type=="MIX_RGB" and layer.inputs[0].default_value==1. and not layer.inputs[0].is_linked
        prior=layer.inputs[1].links[0].from_node.image
        active=layer.inputs[2].links[0].from_node.image
        assert prior==base_image(skin.data.materials[slot]) and active!=prior
        assert image_bits(prior)==source["colour_source"]["current"]["packed_sha256"]
        assert np.array_equal(read_rgb(prior),initial)
        actual=read_rgb(active)
        full=actual.astype(np.int16)-initial.astype(np.int16)
        ny,nx=np.nonzero(np.any(full,axis=-1))
        actions=np.column_stack([nx,ny,full[ny,nx]]).astype(np.int32)
        del full
        np.savez(output/"ACTUAL.npz",actual=actions)
        assigned=sorted(np.flatnonzero(current["materials"]==index).tolist())
        measured("read_actual_packed_branches",start)
        start=perf_counter()
        bpy.ops.wm.open_mainfile(filepath=str(start_file),load_ui=False)
        scene=bpy.context.scene
        skin=subject(scene,source)
        rows,permitted=visibility(scene,skin,source,actions,width,req['box'],req["selected_view"])
        assert assigned==permitted and np.array_equal(rows,actions)
        assert exact(req["delivery"])==path
        bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
        scene=bpy.context.scene
        skin=subject(scene,source)
        layer=base_colour_link(skin.data.materials[index])
        measured("verify_actual_permissions",start)
    else:
        start=perf_counter()
        actions=candidates(req)
        rows,assigned=visibility(scene,skin,source,actions,width,req['box'],req["selected_view"],req.get("requested"))
        measured("full_native_visibility",start)
        assert len(rows)
        start=perf_counter()
        actual,clipped=delta(initial[::-1],rows)
        actual=actual[::-1].copy()
        scratch=Path(os.environ["TEMP"])/"simulated.png"
        assert scratch.resolve().is_relative_to(output.parent)
        write_rgb(scratch,actual)
        edited=bpy.data.images.load(str(scratch),check_existing=False)
        assert np.array_equal(read_rgb(edited),actual)
        edited.pack()
        assert edited.colorspace_settings.name=="sRGB"
        local=material.copy()
        tree=local.node_tree
        base=base_colour_link(local)
        assert base.image==original
        socket=base.outputs['Color'].links[0].to_socket
        changed=tree.nodes.new("ShaderNodeTexImage")
        changed.projection='FLAT'
        changed.extension='CLIP'
        changed.interpolation='Linear'
        changed.image=edited
        if base.inputs[0].is_linked:
            tree.links.new(base.inputs[0].links[0].from_socket,changed.inputs[0])
        layer=tree.nodes.new("ShaderNodeMixRGB")
        layer.inputs[0].default_value=1.
        tree.links.new(base.outputs["Color"],layer.inputs[1])
        tree.links.new(changed.outputs["Color"],layer.inputs[2])
        tree.links.new(layer.outputs["Color"],socket)
        skin.data.materials.append(local)
        for f in assigned:
            skin.data.polygons[f].material_index=len(skin.data.materials)-1
        bpy.context.view_layer.update()
        assert shader_snapshot(local)==shader
        current,key_actual,user_actual=geometry_asset_summary(skin)
        assert keys==key_actual and users==user_actual
        assert all(np.array_equal(current[k],a) for k,a in raw.items() if k!="materials")
        assert assigned==np.flatnonzero(raw["materials"]!=current["materials"]).tolist()
        measured("temporary_layer_only",start)
    for index in (1,2):
        image=layer.inputs[index].links[0].from_node.image
        rgba=np.empty(width*width*4,dtype=np.float32)
        image.pixels.foreach_get(rgba)
        assert np.all(rgba[3::4]==1.)
        del rgba
    observed={}
    state=source_properties(skin)
    phases=[("on",1),("off",0),("on_again",1)]
    if source.get('remote_qa'):
        phases.append(("off_again",0))
    for mode,value in phases:
        layer.inputs[0].default_value=value
        bpy.context.view_layer.update()
        assert studio(scene)==lighting and source_properties(skin)==state
        observed[mode]=render(scene,source,mode)
    for role in VIEW:
        assert np.array_equal(picture(exact(observed["off"][role]['file'])),picture(take(source["views"][role]["file"],"registered_live")))
        assert np.array_equal(picture(exact(observed["on"][role]['file'])),picture(exact(observed["on_again"][role]['file'])))
    if source.get('control')=='shared':
        extra=optics099.verify_shared_usage(skin,source,observed,{"actually_restored_every_authorized_owner":rows[:,:2].tolist()})
        assert extra and extra["other_mesh_physically_shares_these_restored_texels"]==len(rows)
        save(output/"EXTRA.json",{"prior":users,"current":user_actual,"photos":extra})
    bounces=scene.cycles.max_bounces
    for check in ("zero_bounce","base_only"):
        scene.cycles.max_bounces=0 if check=="zero_bounce" else bounces
        if check=="base_only":
            set_albedo(skin)
        for mode,value in (("on",1.),("off",0.)):
            layer.inputs[0].default_value=value
            bpy.context.view_layer.update()
            observed[check+"_"+mode]=render(scene,source,check+"_"+mode)
    assert exact(source["blend"])==start_file
    return dict(role="actual_native_cold_open" if req.get("delivery") else "offline_observation_no_save_no_trial",
        source=source["blend"],delivery=req.get("delivery"),inputs=audit,source_images=identities,
        width=width,mode='Linear',old_rgb_top_sha256=snap_digest(initial[::-1]),new_rgb_top_sha256=snap_digest(actual[::-1]),
        alpha_opaque=True,initial_state=baseline,final_state=state,cameras=camera,lighting=lighting,
        geometry_keys_and_other_users_unchanged=True,permitted_faces=assigned,candidates=len(actions),authorized=len(rows),
        native_support=pin(output/"NATIVE_SUPPORT.json"),images=observed,on_off_on_verified=True,
        stages=timings,wall_s=perf_counter()-wall)


if __name__=="__main__":
    try:
        save(output/"MEASURED.json",execute(read(job)))
    except Exception as exc:
        save(output/"FAILURE.json",dict(first_error=repr(exc),open_records=audit,completed=timings,wall_s=perf_counter()-wall))
        raise
