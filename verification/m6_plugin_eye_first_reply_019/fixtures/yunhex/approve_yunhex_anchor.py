"""Bind an approved cheek source row without consuming private fixture labels."""

from collections import Counter
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path[:0]=[str(HERE),str(HERE.parent/"richie"),str(HERE.parents[2]/"m6_plugin_fengchi_native_refine_016")]
from native_yunhex import audited_arrays, camera_receipt
from native_richie import rays
from native016 import components
from survey_yunhex import RAW, pin, write

FIELDS=("source_triangle","source_polygon","source_vertices","source_corner_loops","barycentric","point_world")


def check_geometry(expected):
    scene=bpy.context.scene
    camera=scene.camera
    bpy.context.view_layer.update()
    if camera_receipt(camera)!=expected:
        raise ValueError("Default opened camera differs from registered camera")
    return scene,camera,audited_arrays(scene.objects["Subject"])


def inspect(output):
    public=RAW/"run_003/public/PUBLIC.json"
    slots=json.loads(public.read_bytes())["slots"]
    reference=slots[0]["reference_blend"]
    if pin(bpy.data.filepath)!=reference:
        raise ValueError("Actual Blender did not load the authorized public approved source")
    record=slots[0]["camera"]
    scene,camera,arr=check_geometry(record)
    registered=slots[0]["pixels"]
    groups=components(arr["triangles"],len(arr["world"]))
    largest=Counter(groups).most_common(4)
    current_rows=rays(scene,camera,registered,arr)
    if any(w["status"]!="first_visible_subject" for w in current_rows):
        raise ValueError("Approved source has no actual visible skin on some registered rays")
    patch=Counter(groups[w["source_triangle"]] for w in current_rows)
    if len(patch)!=1:
        raise ValueError("Registered approved pixels do not form one visible anatomical surface")
    selected=next(iter(patch))
    cx,cy=registered[len(registered)//2]
    candidates=[[cx+dx,cy+dy] for dy in (35,40,44,32,47) for dx in (0,-7,7,-14,14,-19,19)]
    observed=rays(scene,camera,candidates,arr)
    anchor=next(hit for hit in observed if hit["status"]=="first_visible_subject"
                and min(hit["barycentric"])>=.065 and hit["normal_facing"]>=.45
                and groups[hit["source_triangle"]]==selected)
    public_anchor={"pixel":anchor["pixel"],"reference":{key:anchor[key] for key in FIELDS}}
    native_tri=arr["triangles"]
    checks=[]
    for slot in slots:
        if slot["reference_blend"]!=reference:
            # No main skin is released behind the opaque foreground.
            continue
        current=slot["current_blend"]
        bpy.ops.wm.open_mainfile(filepath=current["path"],load_ui=False,use_scripts=False)
        if pin(bpy.data.filepath)!=current:
            raise ValueError("Current native file identity did not reconstruct")
        sc,cam,v=check_geometry(record)
        hit=rays(sc,cam,[anchor["pixel"]],v)[0]
        if (hit["status"]!="first_visible_subject" or not np.array_equal(v["triangles"],native_tri)
                or any(hit[f]!=anchor[f] for f in FIELDS[:4])
                or max(abs(x-y) for x,y in zip(hit["barycentric"],anchor["barycentric"]))>1e-6
                or max(abs(x-y) for x,y in zip(hit["point_world"],anchor["point_world"]))>1e-6):
            raise ValueError("A current scene changed the approved-only peripheral anchor")
        checks.append({"input":current,"native_same_peripheral_cheek":hit})
    if len(checks)!=5:
        raise ValueError("Five stable visible variants required")
    approved_front=RAW/"run_002/read_reference/front.png"
    write(output/"APPROVED_ANCHOR.json",{"status":"pass","pid":os.getpid(),"public_manifest":pin(public),
          "approved_source":reference,"registered_camera":record,"selected_from_only_approved":True,
          "approved_front":pin(approved_front),"anchor":public_anchor,"anchor_raw":anchor,
          "registered_pixels":registered,"registered_skin_component_number":int(selected),
          "registered_skin_component_triangle_count":int(largest and Counter(groups)[selected]),
          "registered_skin_component_vertex_count":int(len(np.unique(arr["triangles"][groups==selected]))),
          "largest_components":[[int(k),int(v)] for k,v in largest],"tested_current_variants":checks,
          "occluded_reference_does_not_receive_public_anchor":True})


if __name__=="__main__":
    out=Path(sys.argv[sys.argv.index("--")+1]).resolve(strict=True)
    if not out.is_relative_to(RAW):
        raise ValueError("Anchor evidence destination outside its private run")
    inspect(out)
