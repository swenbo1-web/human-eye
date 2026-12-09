"""Qualify final guarded half footprint on its own actual Blender draft."""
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
from optics099 import (validate_colour_copy,geometry_asset_summary,evaluated_material_row,
    same_render, render_difference, set_albedo, pin, save)


def main(public, actual, selected, out):
    began=time.perf_counter()
    entry=json.loads(public.read_bytes())["cases"]["texture"]
    box=json.loads(selected.read_bytes())["request"]["box"]
    assert box["x1"]==1018
    source=Path(entry["blend"]["path"])
    assert pin(source)==entry["blend"]
    stored=pin(actual)
    out.mkdir()
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    skin=bpy.context.scene.objects[entry["object_name"]]
    reference=geometry_asset_summary(skin)
    native,world,faces,uv=evaluated_material_row(skin,entry)
    bpy.ops.wm.open_mainfile(filepath=str(actual),load_ui=False)
    scene=bpy.context.scene
    skin=scene.objects[entry["object_name"]]
    switch, changes=validate_colour_copy(skin,reference,None,world,uv,faces,box,entry)
    photos={}
    result={}
    bounces=scene.cycles.max_bounces
    for mode in ("zero_bounces","albedo"):
        if mode=="albedo":
            scene.cycles.max_bounces=bounces
            set_albedo(skin)
        else:
            scene.cycles.max_bounces=0
        for key, number in (("original",0.),("proposal",1.)):
            label=f"{mode}_{key}"
            for row in switch:
                row.inputs[0].default_value=number
            bpy.context.view_layer.update()
            photos[label]=same_render(scene,entry,out,label,("front",))
        result[mode]=render_difference(entry,scene,skin,photos,f"{mode}_original",f"{mode}_proposal",box,("front",))
    assert pin(actual)==stored
    save(out/"FINAL_HALF_099.json",{"actual_preview_clone":stored,"actual_ordinary_scope":pin(selected),
          "original_fixture":entry["blend"],"colours_exact":changes,
          "direct_colour_checks":result,"registered_render_diagnostic_original_size":photos,
          "original_studio_bounces_and_lighting_unchanged_in_the_actual_clone_file":True,
          "pid":os.getpid(),"elapsed_s":time.perf_counter()-began})


if __name__=="__main__":
    main(*[Path(p).resolve() for p in sys.argv[sys.argv.index("--")+1:]])
