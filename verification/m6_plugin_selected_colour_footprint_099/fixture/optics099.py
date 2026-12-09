"""Independent native pixel-footprint and cold image/texture comparisons for 099."""
from hashlib import sha256
from pathlib import Path
import json
import os
import sys
import time

import bpy
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from holdout_stage099 import (clip_native_cell, image_table, material_texture, SIZE, VIEWS, pin, save,
                              read_rgb, write_rgb, tri_square_members, projection, columns)
from cold094 import scene_arrays, base_colour_link, base_image, image_bits


def picture(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    width, height = image.size
    rgba = np.empty((height, width, 4), dtype=np.float32)
    image.pixels.foreach_get(rgba.ravel())
    rgb = np.clip(np.rint(rgba[::-1, :, :3] * 255),0,255).astype(np.uint8)
    bpy.data.images.remove(image)
    return rgb


def compare_images(before, after, mask):
    delta = np.abs(before.astype(np.int16)-after.astype(np.int16)).max(axis=2)[mask]
    return {"pixels": int(mask.sum()), "changed": int(np.count_nonzero(delta)),
            "at_least_4dn": int(np.count_nonzero(delta >= 4)), "max_dn": int(max(delta, default=0))}


def ray_owners(scene, skin, file_meta, mask, protected):
    m = Matrix(file_meta["world_camera"])
    size = file_meta["full_resolution"][0]
    scale = file_meta["scale"]
    deps = bpy.context.evaluated_depsgraph_get()
    direction = m.to_3x3() @ Vector((0,0,-1))
    outcome = {"certain_protected_first_visible": [], "contains_protected_subpixels": [],
               "other_object_first_visible": [], "mixed_or_unresolved": []}
    for y,x in np.argwhere(mask):
        tags = []
        for dx,dy in ((.5,.5),(.12,.12),(.12,.88),(.88,.12),(.88,.88)):
            origin=m @ Vector(((x+dx-size*.5)*scale/size,(size*.5-y-dy)*scale/size,0.))
            hit, p, _, idx, obj, _ = scene.ray_cast(deps,origin,direction,distance=1.)
            if not hit:
                tags.append("background")
            elif obj.original != skin:
                tags.append("other")
            else:
                tags.append("protected" if idx in protected else "licensed")
        coords = [int(x),int(y)]
        if all(q=="protected" for q in tags):
            outcome["certain_protected_first_visible"].append(coords)
        if any(q=="protected" for q in tags):
            outcome["contains_protected_subpixels"].append(coords)
        if any(q=="other" for q in tags):
            outcome["other_object_first_visible"].append(coords)
        if len(set(tags))>1:
            outcome["mixed_or_unresolved"].append(coords)
    return outcome


def evaluated_material_row(skin, entry):
    ar=scene_arrays(skin)
    mat=ar["world"]
    world=ar["points"] @ mat[:3,:3].T + mat[:3,3]
    skin.data.calc_loop_triangles()
    loops=columns(skin.data.loop_triangles,"loops",3,np.int32)
    return ar, world, ar["faces"], ar["uv"][loops].astype(np.float64)*SIZE


def contains(p, box, inset):
    return np.all(p >= [box["x1"]+inset,box["y1"]+inset]) and np.all(p < [box["x2"]-inset,box["y2"]-inset])


def point_bary(cell, xy):
    test=np.linalg.solve(np.column_stack((cell[0]-cell[2],cell[1]-cell[2])),xy-cell[2])
    return np.r_[test,1-test.sum()]


def full_surface_membership(entry, atlas_current, atlas_ref, world, tris, uv, rectangle):
    pts=np.column_stack(np.where(np.any(atlas_current!=atlas_ref,axis=2)))[:,::-1]
    pix=projection(entry["views"]["front"],world[tris].reshape(-1,3)).reshape(len(tris),3,2)
    allowed=set(entry["writable_faces"])-set(entry["protected_faces"])
    rows=[]
    for xy, relevant in zip(pts,tri_square_members(uv,pts),strict=True):
        cell=[]; centre=[]
        for i in relevant:
            polys=clip_native_cell(uv[i],*map(int,xy))
            if len(polys)>=3:
                cell.append(polys@pix[i])
            try:
                exact=point_bary(uv[i],xy+.5)
            except np.linalg.LinAlgError:
                continue
            if exact.min()>=-1e-14:
                centre.append(exact@pix[i])
        assert cell
        mapped=np.vstack(cell)
        left=np.array([rectangle["x1"],rectangle["y1"]])
        right=np.array([rectangle["x2"],rectangle["y2"]])
        rows.append({"uv_xy_bottom":xy.tolist(),"owners":relevant.tolist(),
                     "whole_support_has_permission": bool(set(relevant)<=allowed),
                     "projection_margin_px":float(min((mapped-left).min(),(right-mapped).min())),
                     "viewport_full_footprint": mapped.tolist(), "center_points": np.array(centre).tolist(),
                     "whole_footprint_in_two_pixel_inset": bool(set(relevant)<=allowed and contains(mapped,rectangle,2)),
                     "center_only_unsafe_eligibility": bool(set(relevant)<=allowed and centre and all(
                         contains(p,rectangle,0) for p in centre))})
    return rows


def same_render(scene, entry, root, label, roles):
    frames={}
    for role in roles:
        expected=entry["views"][role]
        scene.camera=scene.objects[role]
        reprojected=np.asarray(scene.camera.matrix_world,dtype=np.float64)
        assert np.array_equal(reprojected,np.asarray(expected["world_camera"]))
        assert scene.camera.data.ortho_scale==expected["scale"] and scene.camera.data.type=="ORTHO"
        assert [scene.render.resolution_x,scene.render.resolution_y]==expected["full_resolution"]
        out=root/f"{label}_{role}.png"
        scene.render.filepath=str(out)
        begin=time.perf_counter_ns()
        assert not out.exists()
        assert bpy.ops.render.render(write_still=True)=={"FINISHED"}
        frames[role]={"file":pin(out),"wall_ns":time.perf_counter_ns()-begin}
    return frames


def render_difference(entry, scene, skin, photographs, source, chosen, box, roles, *, reference=None, repeat=None):
    result={}
    for role in roles:
        prev=picture(Path(photographs[source][role]["file"]["path"]))
        after=picture(Path(photographs[chosen][role]["file"]["path"]))
        each=np.ones(prev.shape[:2],dtype=bool)
        fraction=compare_images(prev,after,each)
        if role=="front":
            area=np.zeros_like(each)
            area[box["y1"]:box["y2"],box["x1"]:box["x2"]]=True
            fraction={"all":fraction, "inside_selected_box":compare_images(prev,after,area),
                      "outside_selected_box":compare_images(prev,after,~area)}
        else:
            fraction={"all":fraction}
        if repeat:
            repeat_pixels=picture(Path(photographs[repeat][role]["file"]["path"]))
            fraction["same_state_repeat_noise"]=compare_images(prev,repeat_pixels,each)
        if reference:
            independent=picture(Path(reference[role]["file"]["path"]))
            pristine=np.all(prev==independent,axis=2)
            residual_before=np.abs(prev.astype(np.int16)-independent).max(axis=2)
            residual_after=np.abs(after.astype(np.int16)-independent).max(axis=2)
            fraction.update({"source_vs_healthy":compare_images(prev,independent,each),
                             "proposal_vs_healthy":compare_images(after,independent,each),
                             "changed_at_originally_exact_healthy_pixel":compare_images(prev,after,pristine),
                             "newly_larger_error_at_pixels":int(np.count_nonzero(residual_after>residual_before)),
                             "largest_error_increase_dn":int((residual_after-residual_before).max())})
        affected=np.any(prev!=after,axis=2)
        protection=set(range(len(skin.data.polygons))) - set(entry["writable_faces"])
        frontmost = ray_owners(scene, skin, entry["views"][role], affected, protection)
        fraction["changed_pixels_readback_first_visible_faces"] = {k:{"number":len(v),"pixels_x_y_top":v}
                 for k,v in frontmost.items()}
        result[role]=fraction
    return result


def set_albedo(skin):
    for material in skin.data.materials:
        tree=material.node_tree
        base=base_colour_link(material)
        assert base and base.type in ("TEX_IMAGE","MIX_RGB")
        output,=[n for n in tree.nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output]
        emitter=tree.nodes.new("ShaderNodeEmission")
        tree.links.new(base.outputs["Color"],emitter.inputs["Color"])
        tree.links.new(emitter.outputs[0],output.inputs["Surface"])


def half_control(public, native_wire, out):
    start=time.perf_counter()
    original=json.loads(public.read_bytes())["cases"]["texture"]
    previous=json.loads(native_wire.read_bytes())
    assert previous["value"]["reason"]=="no_qualified_colour_edit"
    complete=previous["request"]["box"]
    box={**complete,"x1":(complete["x1"]+complete["x2"]+1)//2}
    out.mkdir()
    asset=Path(original["blend"]["path"])
    assert pin(asset)==original["blend"]
    assert bpy.ops.wm.open_mainfile(filepath=str(asset),load_ui=False)=={"FINISHED"}
    scene=bpy.context.scene
    skin=scene.objects[original["object_name"]]
    before=material_texture(skin).image
    actual,coords,tri,uv=evaluated_material_row(skin,original)
    seed=read_rgb(before)
    healthy_asset=Path(original["colour_source"]["reference"]["image"]["path"])
    assert pin(healthy_asset)==original["colour_source"]["reference"]["image"]
    clean=read_rgb(bpy.data.images.load(str(healthy_asset),check_existing=False))
    rows=full_surface_membership(original,seed,clean,coords,tri,uv,box)
    assert len(rows)==197
    role=("front",)
    states={}
    original_bounces=scene.cycles.max_bounces
    comparisons={}
    for mode in ("studio","bounce_zero","albedo"):
        if mode=="bounce_zero":
            scene.cycles.max_bounces=0
        if mode=="albedo":
            scene.cycles.max_bounces=original_bounces
            set_albedo(skin)
        # Diagnostic material variants are process-only and sibling comparisons
        # use exactly the same camera, seed and shading apart from sampled colour.
        base=next(node for node in skin.data.materials[0].node_tree.nodes if node.type=="TEX_IMAGE")
        base.image=before
        states[f"{mode}_before"]=same_render(scene,original,out,f"{mode}_before",role)
        states[f"{mode}_repeat"]=same_render(scene,original,out,f"{mode}_repeat",role)
        for option in ("whole_footprint_in_two_pixel_inset","center_only_unsafe_eligibility"):
            label=f"{mode}_{option}"
            patched=seed.copy()
            picked=[row["uv_xy_bottom"] for row in rows if row[option]]
            for x,y in picked:
                patched[y,x]=clean[y,x]
            path=out/(label+"_CURRENT.png")
            write_rgb(path,patched)
            image=bpy.data.images.load(str(path),check_existing=False)
            base.image=image
            bpy.context.view_layer.update()
            states[label]=same_render(scene,original,out,label,role)
            comparisons[label]={"recovered_texels":len(picked),"visible_effects":render_difference(
                original,scene,skin,states,f"{mode}_before",label,box,role,
                repeat=f"{mode}_repeat")}
            base.image=before
            bpy.data.images.remove(image)
        assert all(np.array_equal(value,evaluated_material_row(skin,original)[0][k]) for k,value in actual.items())
    assert pin(asset)==original["blend"]
    save(out/"HALF_CENTER_NATIVE.json",{"fixture":original["blend"],"actual_original_rpc":pin(native_wire),
         "public_original_box":complete,"partial_right_box":box,"study_only":True,"complete_atlas_differences":rows,
         "photos":states,"comparison":comparisons,"time_s":time.perf_counter()-start,"pid":os.getpid()})


def scalar_socket(socket):
    value = getattr(socket,"default_value",None)
    if isinstance(value,(bool,str,int,float,type(None))):
        return value
    try:
        return list(value)
    except TypeError:
        return value.name


def shader_snapshot(mat):
    nodes=[n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"]
    bsdf, = nodes
    return [{"socket":s.name,"nominal_input":scalar_socket(s), "branches":[
                  [link.from_node.type,link.from_node.name,link.from_socket.name] for link in s.links]}
            for s in bsdf.inputs if s.name!="Base Color"]


def geometry_asset_summary(skin):
    state, vertices, _, _ = evaluated_material_row(skin, None)
    shape=skin.data.shape_keys
    keys={} if shape is None else {k.name:{
        "data":sha256(columns(k.data,"co",3,np.float32).tobytes()).hexdigest(),
        "mute":k.mute,"value":k.value,"relative":k.relative_key.name if k.relative_key else None}
        for k in shape.key_blocks}
    others={}
    for obj in bpy.context.scene.objects:
        if obj.type!="MESH" or obj==skin:
            continue
        mesh=obj.data
        mat = []
        for slot in obj.material_slots:
            q=slot.material
            if q.use_nodes:
                direct=base_image(q)
                mat.append({"name":q.name,"shader_other_channels":shader_snapshot(q),
                            "packed_base":image_bits(direct)})
            else:
                mat.append({"name":q.name,"rgba":list(q.diffuse_color)})
        mesh.calc_loop_triangles()
        others[obj.name]={"points_sha256":sha256(columns(mesh.vertices,"co",3,np.float32)).hexdigest(),
                          "triangles_sha256":sha256(columns(mesh.loop_triangles,"vertices",3,np.int32)).hexdigest(),
                          "native_normals_sha256":sha256(columns(mesh.corner_normals,"vector",3,np.float32)).hexdigest(),
                          "material_assignments_sha256":sha256(columns(mesh.polygons,"material_index",1,np.int32)).hexdigest(),
                          "true_UV_sha256":{row.name:sha256(columns(row.data,"uv",2,np.float32)).hexdigest()
                                            for row in mesh.uv_layers},
                          "world":list(map(list,obj.matrix_world)), "all_materials":mat}
    return state,keys,others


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
        assert all(n.type=="TEX_IMAGE" and n.interpolation=="Closest" and n.extension=="CLIP" for n in (branch_a,branch_b))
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
                  "packed_seed_closest_clip_unchanged":True,"proven_boundary_violation_count":invalid,
                  "per_slot_actual_delivery":committed,"primary_texture_changed_pixels":len(footprint),
                  "actually_restored_every_authorized_owner":sorted(recovered),
                  "remaining_texels_with_native_owners":[fact for cell,fact in footprint_by_coord.items() if cell not in recovered],
                  "preserved_original_box":whole}


def verify_shared_usage(skin, entry, photos, changed):
    plate=bpy.context.scene.objects.get("Independent UV user")
    if not plate:
        return None
    active=base_image(skin.data.materials[entry["material_slot"]])
    assert len(plate.material_slots)==1 and base_image(plate.material_slots[0].material)==active
    assert image_bits(active)==entry["colour_source"]["current"]["packed_sha256"]
    local=columns(plate.data.uv_layers[entry["uv_map"]].data,"uv",2,np.float32)*SIZE
    lo,hi=local.min(axis=0),local.max(axis=0)
    overlap=sum(bool(np.all(np.asarray(cell)>lo) and np.all(np.asarray(cell)+1<hi))
                for cell in changed["actually_restored_every_authorized_owner"])
    assert overlap
    world=np.asarray([list(plate.matrix_world@v.co) for v in plate.data.vertices])
    out={}
    for role, camera in entry["views"].items():
        poly=projection(camera,world)
        center=poly.mean(0)
        poly=poly[np.argsort(np.arctan2(poly[:,1]-center[1],poly[:,0]-center[0]))]
        pre,post=(picture(Path(photos[q][role]["file"]["path"])) for q in ("off","on"))
        yy,xx=np.ogrid[:pre.shape[0],:pre.shape[1]]
        inside=np.ones(pre.shape[:2],dtype=bool)
        for p,q in zip(poly,np.roll(poly,-1,axis=0)):
            dx,dy=q-p
            inside &= dx*(yy+.5-p[1])-dy*(xx+.5-p[0])>np.hypot(dx,dy)
        delta=compare_images(pre,post,inside)
        out[role]={"independent_projected_plate":poly.tolist(),"actual_same_lighting_photographic_comparison":delta}
    return {"packed_shared_original_rgb_unchanged":True,"true_other_UV_min":lo.tolist(),"true_other_UV_max":hi.tolist(),
            "other_mesh_physically_shares_these_restored_texels":overlap,"original_photo_comparison":out}

def delivery(public_filename, case, candidate_filename, box_filename, out_name, expected_filename):
    start=time.perf_counter()
    public=Path(public_filename)
    destination=Path(out_name)
    proof=Path(expected_filename) if expected_filename!="-" else None
    selected=json.loads(Path(box_filename).read_bytes())
    box = selected.get("box", selected)
    if "request" in selected:
        box=selected["request"]["box"]
    entry=json.loads(public.read_bytes())["cases"][case]
    source=Path(entry["blend"]["path"])
    assert pin(source)==entry["blend"]
    actual=Path(candidate_filename)
    file_fingerprint=pin(actual)
    destination.mkdir()
    assert bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)=={"FINISHED"}
    skin=bpy.context.scene.objects[entry["object_name"]]
    untouched=geometry_asset_summary(skin)
    baseline_geo, world, triangles, uv=evaluated_material_row(skin,entry)
    assert bpy.ops.wm.open_mainfile(filepath=str(actual),load_ui=False)=={"FINISHED"}
    scene=bpy.context.scene
    skin=scene.objects[entry["object_name"]]
    layers,recovered=validate_colour_copy(skin,untouched,
        json.loads(proof.read_bytes()) if proof else None,world,uv,triangles,box,entry)
    roles=VIEWS
    references=entry["colour_source"]["reference"]["views"]
    camera_proof={}
    for role,source_ref in entry["views"].items():
        obj=scene.objects[role]
        row = []
        for f in sorted(set(entry["writable_faces"])):
            for vertex in triangles[f]:
                p,e=Vector(world[vertex]),projection(source_ref,np.array([world[vertex]]))[0]
                uvw=world_to_camera_view(scene,obj,p)
                q=np.array([uvw.x,1-uvw.y])*source_ref["full_resolution"][0]
                row.append(np.max(np.abs(q-e)))
        camera_proof[role]={"vertex_projections_checked":len(row),"max_px_difference":float(max(row))}
    photos={}
    modes={}
    original_bounces = scene.cycles.max_bounces
    for state,weight in (("on",1.),("off",0.),("off_repeat",0.),("on_again",1.)):
        for layer in layers: layer.inputs[0].default_value=weight
        bpy.context.view_layer.update()
        photos[state]=same_render(scene,entry,destination,state,roles)
    modes["studio_actual"]=render_difference(entry,scene,skin,photos,"off","on",box,roles,reference=references,repeat="off_repeat")
    shared_proof=verify_shared_usage(skin,entry,photos,recovered)
    packing={}
    for role in roles:
        photo=entry["views"][role]["file"]
        no_paint_off=photos["off"][role]["file"]
        off_same=np.array_equal(picture(Path(photo["path"])),picture(Path(no_paint_off["path"])))
        on_same=np.array_equal(picture(Path(photos["on"][role]["file"]["path"])),picture(Path(photos["on_again"][role]["file"]["path"])))
        packing[role]={"ordinary_input_actual_source_equal_when_layer_off":off_same,"on_reenable_exact_pixels":on_same}
    roles=("front",)
    for mode in ("zero_bounces","albedo"):
        if mode=="zero_bounces":
            scene.cycles.max_bounces=0
        else:
            scene.cycles.max_bounces=original_bounces
            set_albedo(skin)
        for state,weight in (("off",0.),("on",1.)):
            for layer in layers: layer.inputs[0].default_value=weight
            bpy.context.view_layer.update()
            photos[f"{mode}_{state}"]=same_render(scene,entry,destination,f"{mode}_{state}",roles)
        modes[mode]=render_difference(entry,scene,skin,photos,f"{mode}_off",f"{mode}_on",box,roles)
    assert pin(actual)==file_fingerprint and pin(source)==entry["blend"]
    save(destination/"DELIVERY_NATIVE_099.json",{"owned_ordinary_file":file_fingerprint,
         "case":case,"current_ordinary_source":entry["blend"],"score_plan":pin(proof) if proof else None,
         "scene_pose_exact":camera_proof,"actual_native_data_and_texture":recovered,"switch_reopen":packing,
         "actual_other_object_shared_uv_and_render":shared_proof,
         "original_photographs":photos,"actual_matched_lighting_and_diagnostic_differences":modes,
         "independent_pid":os.getpid(),"wall_s":time.perf_counter()-start})

if __name__=="__main__":
    method,*args=sys.argv[sys.argv.index("--")+1:]
    if method=="half":
        half_control(*[Path(p).resolve() for p in args])
    else:
        delivery(*args)
