"""Cold-open an ordinary 100 trial or delivery and render its physical on/off states."""
from pathlib import Path
import json
import os
import sys
import time

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from render100 import studio, source_properties
from optics099 import (pin, save, geometry_asset_summary, evaluated_material_row, base_colour_link,
                       shader_snapshot, same_render, verify_shared_usage, picture, validate_colour_copy,
                       render_difference, set_albedo)
from causal100 import camera_state


def ensure(path):
    p=Path(path["path"])
    assert pin(p)==path
    return p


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
    shader=shader_snapshot(original)
    before_snapshot.update(exact_registered_native=native,original_shading=shader,studio=optics,views=camera)
    # This branch changes only the subject's base-colour input in the isolated renderer.
    copy=original.copy()
    after=base_colour_link(copy)
    after.image=bpy.data.images.load(str(reference),check_existing=False)
    assert after.image.colorspace_settings.name==base_colour_link(original).image.colorspace_settings.name=="sRGB"
    assert after.interpolation=="Closest" and after.extension=="CLIP"
    skin.data.materials[original_slot]=copy
    bpy.context.view_layer.update()
    assert studio(scene)==optics and shader_snapshot(copy)==shader and source_properties(skin)==native
    photos={"registered_reference":same_render(scene,entry,output,"registered_reference",("front","oblique"))}
    assert bpy.ops.wm.open_mainfile(filepath=str(model),load_ui=False)=={"FINISHED"}
    scene=bpy.context.scene
    skin=scene.objects[entry["object_name"]]
    assert camera==camera_state(scene,entry) and studio(scene)==optics
    assert shader_snapshot(skin.data.materials[original_slot])==shader
    picked=job["selected_view"]
    box=job["box"]
    # The reusable 099 exact-UV clipper uses the "front" key for its selected view only.
    inspection={**entry,"views":{**entry["views"],"front":entry["views"][picked]}}
    layers,actual=validate_colour_copy(skin,before_native,None,world,uv,triangles,box,inspection)
    assert len(layers)==1
    actual_native=source_properties(skin)
    assert not actual["proven_boundary_violation_count"]
    slots=actual["per_slot_actual_delivery"]
    assert len(slots)==1 and len(slots[0]["actual_atlas_texels"])==len(actual["actually_restored_every_authorized_owner"])
    for mode,weight in (("on",1),("off",0),("off_repeat",0),("on_again",1)):
        for layer in layers:
            layer.inputs[0].default_value=float(weight)
        bpy.context.view_layer.update()
        assert studio(scene)==optics and source_properties(skin)==actual_native
        photos[mode]=same_render(scene,entry,output,mode,("front","oblique"))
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
            photos[label]=same_render(scene,entry,output,label,(picked,))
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


if __name__=="__main__":
    audit(*[Path(value).resolve() for value in sys.argv[sys.argv.index("--")+1:]])
