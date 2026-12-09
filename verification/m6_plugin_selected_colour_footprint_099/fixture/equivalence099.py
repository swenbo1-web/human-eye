"""Check final ordinary variant and benchmark layer against real frozen packed snapshots."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
import os

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from optics099 import (geometry_asset_summary, evaluated_material_row, shader_snapshot, base_image,
                        base_colour_link, read_rgb, pin, save)


def native_state(entry, path):
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
    scene=bpy.context.scene
    skin=scene.objects[entry["object_name"]]
    geometry,shapes,neighbours=geometry_asset_summary(skin)
    material_data={}
    for mat in sorted(set(geometry["materials"])):
        material=skin.data.materials[mat]
        option=base_colour_link(material)
        nodes=[option] if option.type=="TEX_IMAGE" else [s.links[0].from_node for s in option.inputs[1:3]]
        material_data[int(mat)]={"base_inputs_and_switch_type":option.type,
              "switch_value":float(option.inputs[0].default_value) if option.type=="MIX_RGB" else None,
              "rgb_image_sha256":[sha256(read_rgb(n.image).tobytes()).hexdigest() for n in nodes],
              "projection":[[n.interpolation,n.extension,n.projection] for n in nodes],
              "other_channel_inputs":shader_snapshot(material)}
    r=scene.render
    c=scene.cycles
    camera_data={k:[list(map(list,scene.objects[k].matrix_world)),scene.objects[k].data.ortho_scale,
                    scene.objects[k].data.shift_x,scene.objects[k].data.shift_y] for k in ("front","oblique")}
    fixed={"engine":r.engine,"resolution":[r.resolution_x,r.resolution_y,r.resolution_percentage],
          "cycles":[c.samples,c.seed,c.max_bounces,c.use_denoising,c.pixel_filter_type,c.filter_width],
          "image_settings":[r.image_settings.file_format,r.image_settings.color_mode,r.image_settings.color_depth],
          "camera":camera_data,"shape":shapes,"other":neighbours,"materials":material_data,
          "native":{name:sha256(data.tobytes()).hexdigest() for name,data in geometry.items()}}
    return fixed


def same_actual_native(public,previous,final,receipt,case):
    begun=time.perf_counter()
    entry=json.loads(public.read_bytes())["cases"][case]
    a,b=[native_state(entry,path) for path in (previous,final)]
    matches={k:a[k]==b[k] for k in a}
    assert all(matches.values())
    save(receipt,{"exact_pair_of_engineering_files":[pin(previous),pin(final)],"ordinary_fixture":entry["blend"],
                  "equivalent_native_scientific_payload":matches,"paired_verified_actual_layer":b,
                  "no_view_or_model_timing_claim":True,"elapsed_s":time.perf_counter()-begun,"pid":os.getpid()})


if __name__=="__main__":
    *p,case=sys.argv[sys.argv.index("--")+1:]
    same_actual_native(*[Path(x).resolve() for x in p],case)
