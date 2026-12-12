"""Render before/eligible/reference/adverse with one unaltered set of Blender optics."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_selected_colour_footprint_099"/"fixture"))
from optics099 import (base_colour_link, geometry_asset_summary, same_render,
                       shader_snapshot, set_albedo, pin, save, read_rgb, write_rgb)


def source_properties(skin):
    geo, keys, others=geometry_asset_summary(skin)
    return {"native_rows":{name:sha256(array.tobytes()).hexdigest() for name,array in geo.items()},
            "native_keys":keys,"material_and_users":others}


def studio(scene):
    render=scene.render
    cycles=scene.cycles
    return {"unit_m":scene.unit_settings.scale_length,"frame":[scene.frame_current,scene.frame_subframe],
            "engine":render.engine,"resolution":[render.resolution_x,render.resolution_y,render.resolution_percentage],
            "samples":cycles.samples,"seed":cycles.seed,"max_bounces":cycles.max_bounces,
            "filter_size_px":[cycles.pixel_filter_type,cycles.filter_width,render.filter_size],
            "colour_encoding":[render.image_settings.file_format,render.image_settings.color_mode,
                               render.image_settings.color_depth],
            "tone":[scene.view_settings.view_transform,scene.view_settings.look,scene.view_settings.exposure,
                    scene.view_settings.gamma],
            "camera":[(role,list(map(list,scene.objects[role].matrix_world)),scene.objects[role].data.ortho_scale)
                      for role in ("front","oblique")]}


def role_legal(job, role):
    assert isinstance(job["public_authorized"],list) and not set(job["public_authorized"])&set(job["hard_protection"])
    owned=job["physical_scope"][role]
    # Reference is an appearance-only in-memory branch on the independently
    # registered same-source subject. No full colour write is authorized live.
    if role in ("eligible_prediction","adverse"):
        assert owned and set(owned)<=set(job["public_authorized"]) and not set(owned)&set(job["hard_protection"])
    elif role=="registered_same_studio_reference":
        return None
    else:
        assert not owned
    return owned


def run(job_file,dest):
    start=time.perf_counter()
    j=json.loads(job_file.read_bytes())
    assert not set(j)&{"healthy_photo","scoring_reference","wrong_light_photo"}
    pinned_source=j["current_native_blend"]
    src=Path(pinned_source["path"])
    assert pin(src)==pinned_source
    dest.mkdir()
    assert bpy.ops.wm.open_mainfile(filepath=str(src),load_ui=False)=={"FINISHED"}
    scene=bpy.context.scene
    skin=scene.objects[j["object"]]
    assert studio(scene)["frame"]==j["frame"]
    assert studio(scene)["unit_m"]==j["units_m"]
    geometry=source_properties(skin)
    optics=studio(scene)
    true_material=skin.data.materials[j["original_material_slot"]]
    original_shading=shader_snapshot(true_material)
    true_base=base_colour_link(true_material)
    assert (true_base.type,true_base.extension,true_base.interpolation)==("TEX_IMAGE","CLIP","Closest")
    all_faces=np.asarray([row.material_index for row in skin.data.polygons])
    assert np.all(all_faces==j["original_material_slot"])
    editing=true_material.copy()
    skin.data.materials.append(editing)
    work_slot=len(skin.data.materials)-1
    under=base_colour_link(editing)
    assert shader_snapshot(editing)==original_shading and (under.type,under.extension,under.interpolation)==(
        "TEX_IMAGE","CLIP","Closest")
    actual_current=read_rgb(true_base.image)
    assert sha256(bytes(true_base.image.packed_file.data)).hexdigest()==j["currently_used_atlas"]["sha256"]
    target_path=Path(j["trusted_same_source_rgb"]["path"])
    assert pin(target_path)==j["trusted_same_source_rgb"]
    reference=bpy.data.images.load(str(target_path),check_existing=False)
    assert reference.colorspace_settings.name==true_base.image.colorspace_settings.name=="sRGB"
    rgb_ref=read_rgb(reference)
    intended=actual_current.copy()
    for point in j["frozen_atlas_indices"]["same_candidate_science_texel_top_left"]:
        x,y=point
        intended[1023-y,x]=rgb_ref[1023-y,x]
    material_partial=dest/"hypothesis_allowed_current.png"
    write_rgb(material_partial,intended)
    altered=bpy.data.images.load(str(material_partial),check_existing=False)
    bad=Path(j["reversed_authorized_counterfactual"]["path"])
    assert pin(bad)==j["reversed_authorized_counterfactual"]
    adverse=bpy.data.images.load(str(bad),check_existing=False)
    assert np.array_equal(np.any(intended!=actual_current,axis=2),np.any(read_rgb(adverse)!=actual_current,axis=2))
    assert all(img.colorspace_settings.name=="sRGB" for img in (altered,adverse))
    frame_records={}
    material_rows={}
    for role,image in (
        ("before",None),("eligible_prediction",altered),
        ("registered_same_studio_reference",reference),("adverse",adverse),("before_repeat",None)
    ):
        started=time.perf_counter()
        independent=role_legal(j,role)
        if independent is None:
            permitted=list(range(len(skin.data.polygons)))
        else:
            permitted=independent
        restored=all_faces.copy()
        if image is not None:
            under.image=image
            restored[permitted]=work_slot
        skin.data.polygons.foreach_set("material_index",restored)
        bpy.context.view_layer.update()
        actual=source_properties(skin)
        assert actual["native_keys"]==geometry["native_keys"] and actual["material_and_users"]==geometry["material_and_users"]
        assert all(actual["native_rows"][x]==y for x,y in geometry["native_rows"].items() if x!="materials")
        assert optics==studio(scene)
        assert shader_snapshot(skin.data.materials[work_slot])==original_shading
        outputs=same_render(scene,j,dest,role,("front","oblique"))
        frame_records[role]={"views":outputs,"wall_s":time.perf_counter()-started}
        material_rows[role]={"private_only_subject_assignments":len(permitted),
                             "original_non_assignment_native_state_exact":True}
    assert pin(src)==pinned_source
    save(dest/"RAW_NATIVE.json",{"job":pin(job_file),"scene_source":pinned_source,"exact_optics":optics,
         "base_native_state":geometry,"physical_scope_control":material_rows,"renders":frame_records,
         "healthy_photo_access_in_render_process":False,"source_preserved":True,"pid":os.getpid(),
         "elapsed_s":time.perf_counter()-start})


if __name__=="__main__":
    run(*[Path(value).resolve() for value in sys.argv[sys.argv.index("--")+1:]])
