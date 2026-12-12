"""Blender-only readback. Adapt the 099/100 native validation to both samplers, reuse 102 optics, measure separate cold phases, decode both full packed branches."""
from pathlib import Path
from hashlib import sha256
from time import perf_counter
import sys
import json

import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_dense_skin_colour_102/fixture"))
import cold102
import optics099
import prepare094

job,out,width,SAMPLER=sys.argv[sys.argv.index("--")+1:]
import bpy
import time
import os
from cold100 import (ensure,studio,source_properties,camera_state,shader_snapshot,save,pin)
from optics099 import (geometry_asset_summary,evaluated_material_row,base_colour_link,picture,verify_shared_usage,
                       render_difference,set_albedo,base_image,read_rgb,image_bits,projection)
import footprint102 as fp
from fractions import Fraction as Q


def full_surface_membership(scope,seed,reference,world,tris,uv,box):
    size=fp.SIZE=int(width)
    fp.EPS=Q(size,2**20)+(Q(1,2) if SAMPLER=="Linear" else 0)
    pixels=projection(scope["views"]["front"],world[tris].reshape(-1,3)).reshape(len(tris),3,2)
    cells=[(int(x),int(y)) for y,x in np.argwhere(np.any(seed!=reference,axis=2))]
    allowed=set(scope["writable_faces"])-set(scope["protected_faces"])
    rows={(x,y):[] for x,y in cells}
    for i,y,x in fp.all_pairs(uv,cells):
        support=fp.clipping(uv[i],x,y)
        if support:
            rows[x,y].append((i,np.asarray(support,float)@pixels[i]))
    result=[]
    for xy,polys in rows.items():
        owners=[face for face,_ in polys]
        mapped=np.vstack([p for _,p in polys])
        margin=min((mapped-[box["x1"],box["y1"]]).min(),([box["x2"],box["y2"]]-mapped).min())
        result.append({"uv_xy_bottom":xy,"owners":owners,"projection_margin_px":float(margin),
                       "whole_support_has_permission":set(owners)<=allowed})
    return result


def validate_colour_copy(skin, source, proofmask, pose, uv, triangle, whole, scope):
    source_arr, keys_reference, others_reference=source
    current_arr, keys_from_file, others_from_file=geometry_asset_summary(skin)
    fixed_science={k:bool(np.array_equal(a,current_arr[k])) for k,a in source_arr.items() if k!="materials"}
    protected=sorted(set(range(len(current_arr["materials"])))-set(scope["writable_faces"]))
    raw_mat=source_arr["materials"]
    new_mat=current_arr["materials"]
    assert all(fixed_science.values()) and keys_from_file==keys_reference and others_from_file==others_reference
    assert np.array_equal(raw_mat[protected],new_mat[protected])
    new_used=set(np.unique(new_mat[raw_mat!=new_mat]))
    assert new_used
    source_image=base_image(skin.data.materials[scope["material_slot"]])
    seed=read_rgb(source_image)
    assert image_bits(source_image)==scope["colour_source"]["current"]["packed_sha256"]
    prior_image=bpy.data.images.load(scope["colour_source"]["reference"]["image"]["path"],check_existing=False)
    reference=read_rgb(prior_image)
    committed=[]
    recovered=set()
    footprint=full_surface_membership(scope,seed,reference,pose,triangle,uv,whole)
    footprint_by_coord={tuple(r["uv_xy_bottom"]):r for r in footprint}
    if proofmask:
        targets={(r["x_bottom"],r["y_bottom"]) for r in proofmask["score_points"]}
        assert targets==set(footprint_by_coord)
    primary_shading=shader_snapshot(skin.data.materials[scope["material_slot"]])
    switches=[]
    invalid=0
    for ix in sorted(new_used):
        mat=skin.data.materials[ix]
        assert shader_snapshot(mat)==primary_shading
        layer=base_colour_link(mat)
        assert layer.type=="MIX_RGB" and layer.name.startswith("Human Eye - Local Colour")
        assert layer.inputs[0].default_value==1. and not layer.inputs[0].is_linked
        assert all(s.inputs[0].default_value==1. for s in switches)
        branch_a=layer.inputs[1].links[0].from_node
        branch_b=layer.inputs[2].links[0].from_node
        assert branch_a.image==source_image and branch_b.image!=source_image
        assert all(n.type=="TEX_IMAGE" and n.interpolation==SAMPLER and n.projection=="FLAT" and n.image.colorspace_settings.name=="sRGB" and n.extension=="CLIP" for n in (branch_a,branch_b))
        switches.append(layer)
        correct=read_rgb(branch_b.image)
        revised={}
        moved=set()
        for y,x in np.argwhere(np.any(correct!=seed,axis=2)):
            point=(int(x),int(y))
            moved.add(point)
            source_footprint=footprint_by_coord.get(point)
            if source_footprint is None or source_footprint["projection_margin_px"]<0 or not source_footprint["whole_support_has_permission"]:
                invalid+=1
            assert source_footprint is not None and np.array_equal(correct[y,x],reference[y,x])
            revised[point]=source_footprint
        faces=set(np.flatnonzero(new_mat==ix).tolist())
        recovered|={point for point,fact in revised.items() if set(fact["owners"])<=faces}
        committed.append({"material_slot":int(ix),"factor":layer.inputs[0].default_value,
                          "packed_current":pin(Path(scope["colour_source"]["current"]["image"]["path"])),
                          "packed_edit_sha":image_bits(branch_b.image),
                          "actual_native_assignments":sorted(faces),"actual_atlas_texels":sorted(moved)})
    return switches,{"all_native_except_permitted_material_assignments":fixed_science,"old_shape_keys_exact":True,
                  "non_target_objects_and_other_channels_exact":True,"protected_native_face_count":len(protected),
                  "packed_seed_registered_sampler_unchanged":True,"proven_boundary_violation_count":invalid,
                  "per_slot_actual_delivery":committed,"primary_texture_changed_pixels":len(footprint),
                  "actually_restored_every_authorized_owner":sorted(recovered),
                  "remaining_texels_with_native_owners":[fact for cell,fact in footprint_by_coord.items() if cell not in recovered],
                  "preserved_original_box":whole}


profile=[]
hashes={}


def record(name,start):
    end=perf_counter()
    profile.append(dict(phase=name,elapsed_s=end-start,start_s=start-initial,end_s=end-initial))


def measure(skin,*args):
    start=perf_counter()
    switches,details=validate_colour_copy(skin,*args)
    assert len(switches)==1
    layer=switches[0]
    for label,index in (("unchanged",1),("activated",2)):
        image=layer.inputs[index].links[0].from_node.image
        actual=prepare094.read_rgb(image)
        hashes[label]=dict(rgb_top_left_sha256=sha256(np.ascontiguousarray(actual[::-1])).hexdigest(),
                           size=list(image.size),packed_sha256=optics099.image_bits(image),
                           colour_space=image.colorspace_settings.name)
        assert tuple(image.size)==(int(width),int(width))
        alpha=np.empty(int(width)**2*4,np.float32)
        image.pixels.foreach_get(alpha)
        assert np.all(alpha[3::4]==1.)
        del alpha
    details.update(interpolation=SAMPLER,alpha_opaque=True)
    record("native_and_both_full_atlases",start)
    return switches,details


def render(scene,entry,root,label,roles):
    start=perf_counter()
    outputs=cold102.both(scene,entry,root,label,roles)
    record("render_both_"+label,start)
    return outputs


def mesh_uv(skin,entry):
    mesh=skin.data
    assert mesh.uv_layers.active.name==entry["uv_map"]
    for mat in mesh.materials:
        for tex in mat.node_tree.nodes:
            if tex.type=="TEX_IMAGE":
                assert tex.interpolation==SAMPLER and tex.extension=="CLIP" and tex.projection=="FLAT"
                assert tex.image.colorspace_settings.name=="sRGB"
    return True


def audit(job_path, output):
    begin=time.perf_counter()
    job=json.loads(job_path.read_bytes())
    output.mkdir()
    entry=job["scope"]
    # The cold worker receives only original model, source photos, approved colour and actual trial.
    assert not entry["colour_source"]["reference"].get("views")
    source=ensure(entry["blend"])
    model=ensure(job["active_or_saved_file"])
    reference=ensure(entry["colour_source"]["reference"]["image"])
    before_snapshot={}
    assert bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)=={"FINISHED"}
    scene=bpy.context.scene
    skin=scene.objects[entry["object_name"]]
    before_native=geometry_asset_summary(skin)
    before_geo, world, triangles, uv=evaluated_material_row(skin,entry)
    with np.load(ensure(entry["native"]),allow_pickle=False) as raw:
        assert all(np.array_equal(raw[key],array) for key,array in before_geo.items())
    optics=studio(scene)
    camera=camera_state(scene,entry)
    native=source_properties(skin)
    original_slot=entry["material_slot"]
    original=skin.data.materials[original_slot]
    assert mesh_uv(skin,entry)
    with np.load(ensure(entry["native"]),allow_pickle=False) as registry:
        assert str(registry["texel_interpolation"])==SAMPLER if "texel_interpolation" in registry else SAMPLER=="Closest"
    shader=shader_snapshot(original)
    before_snapshot.update(exact_registered_native=native,original_shading=shader,studio=optics,views=camera)
    # This branch changes only the subject's base-colour input in the isolated renderer.
    copy=original.copy()
    after=base_colour_link(copy)
    after.image=bpy.data.images.load(str(reference),check_existing=False)
    assert after.image.colorspace_settings.name==base_colour_link(original).image.colorspace_settings.name=="sRGB"
    assert after.interpolation==SAMPLER and after.projection=="FLAT" and after.extension=="CLIP"
    skin.data.materials[original_slot]=copy
    bpy.context.view_layer.update()
    assert studio(scene)==optics and shader_snapshot(copy)==shader and source_properties(skin)==native
    photos={"registered_reference":render(scene,entry,output,"registered_reference",("front","oblique"))}
    assert bpy.ops.wm.open_mainfile(filepath=str(model),load_ui=False)=={"FINISHED"}
    scene=bpy.context.scene
    skin=scene.objects[entry["object_name"]]
    assert camera==camera_state(scene,entry) and studio(scene)==optics
    assert shader_snapshot(skin.data.materials[original_slot])==shader
    picked=job["selected_view"]
    box=job["box"]
    # The reusable 099 exact-UV clipper uses the "front" key for its selected view only.
    inspection={**entry,"views":{**entry["views"],"front":entry["views"][picked]}}
    layers,actual=measure(skin,before_native,None,world,uv,triangles,box,inspection)
    assert len(layers)==1
    actual_native=source_properties(skin)
    assert not actual["proven_boundary_violation_count"]
    slots=actual["per_slot_actual_delivery"]
    assert len(slots)==1 and len(slots[0]["actual_atlas_texels"])==len(actual["actually_restored_every_authorized_owner"])
    for mode,weight in (("on",1),("off",0),("off_repeat",0),("on_again",1)):
        for layer in layers:
            layer.inputs[0].default_value=float(weight)
        bpy.context.view_layer.update()
        assert mesh_uv(skin,entry)
        assert studio(scene)==optics and source_properties(skin)==actual_native
        photos[mode]=render(scene,entry,output,mode,("front","oblique"))
    assert all(np.array_equal(picture(ensure(photos[mode][role]["file"])),
                              picture(ensure(photos[repeat][role]["file"])))
               for role in ("front","oblique") for mode,repeat in (("on","on_again"),("off","off_repeat")))
    assert all(np.array_equal(picture(ensure(photos["off"][role]["file"])),
                              picture(ensure(entry["views"][role]["file"]))) for role in ("front","oblique"))
    evidence={"studio":render_difference(entry,scene,skin,photos,"off","on",box,("front","oblique"),
                                           reference=photos["registered_reference"],repeat="off_repeat")}
    shared=verify_shared_usage(skin,entry,photos,actual)
    if job["case"]=="shared":
        assert shared and shared["packed_shared_original_rgb_unchanged"]
    original_bounces=scene.cycles.max_bounces
    for mode in ("zero_bounces","base_only"):
        if mode=="zero_bounces":
            scene.cycles.max_bounces=0
        else:
            scene.cycles.max_bounces=original_bounces
            set_albedo(skin)
        for group,weight in (("on",1),("off",0)):
            for layer in layers:
                layer.inputs[0].default_value=float(weight)
            bpy.context.view_layer.update()
            label=mode+"_"+group
            photos[label]=render(scene,entry,output,label,(picked,))
        # This prior diagnostic computes the outside-box subregion only for a front-frame selection.
        evidence[mode]=render_difference(entry,scene,skin,photos,mode+"_off",mode+"_on",box,(picked,))
    assert ensure(entry["blend"])==source and ensure(job["active_or_saved_file"])==model
    save(output/"NATIVE.json",{"readback_job":pin(job_path),"reference_texture":pin(reference),
        "case":job["case"],"source_native":before_snapshot,"actual_readback_source":pin(model),
        "ordinary_role":job["ordinary_role"],"actual_native":actual_native,"physical_restoration":actual,
        "other_user_uv_and_render":shared,"camera_and_studio_identity":True,"on_off_on_pixels_exact":True,
        "off_returns_actual_source":True,"no_forecast_or_healthy_photograph_read_in_render":True,
        "original_photographs":photos,"effects":evidence,"selected_view":picked,
        "native_worker_pid":os.getpid(),"elapsed_s":time.perf_counter()-begin})


cold102.set_size(int(width))
initial=perf_counter()
audit(Path(job),Path(out))
wall=perf_counter()-initial
with Path(out,"STAGES.json").open("x") as output:
    json.dump({"elapsed_s":wall,"stages":profile,"unallocated_s":wall-sum(row["elapsed_s"] for row in profile),
               "cold_full_atlas":hashes},output,indent=2)
