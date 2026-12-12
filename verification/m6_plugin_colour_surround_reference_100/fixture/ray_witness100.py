"""Read first surface identity for original-studio exterior changed pixels."""
from pathlib import Path
import json
import os
import sys
import time

import bpy
from mathutils import Matrix,Vector
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_selected_colour_footprint_099"/"fixture"))
from optics099 import picture,pin,save
OFFSETS=((.5,.5),(.12,.12),(.88,.12),(.12,.88),(.88,.88))


def native_rays(scene,obj,camera,x,y,allowed,protected):
    m=Matrix(camera["world_camera"])
    size=camera["full_resolution"][0]
    scale=camera["scale"]
    direction=m.to_3x3()@Vector((0,0,-1))
    graph=bpy.context.evaluated_depsgraph_get()
    rows=[]
    for dx,dy in OFFSETS:
        origin=m@Vector((((x+dx)/size-.5)*scale,(.5-(y+dy)/size)*scale,0.))
        hit, xyz, n, face, hit_obj,_=scene.ray_cast(graph,origin,direction,distance=1.)
        if hit and hit_obj.original==obj:
            label="registered_hard_protected" if face in protected else "authorized_skin" if face in allowed else "nonwritable_or_unregistered_skin"
        else:
            label="other_or_background"
        rows.append({"sample_xy":[x+dx,y+dy],"hit_class":label,
                     "first_layer":hit_obj.original.name if hit else None,
                     "native_face":face if hit else None,"world_m":list(xyz) if hit else None})
    same={item["hit_class"] for item in rows}
    return (next(iter(same)) if len(same)==1 else "mixed_source_at_five_samples"),rows


def trace(scoring,output):
    started=time.perf_counter()
    source=json.loads(scoring.read_bytes())
    result={}
    for label,data in source["tabs"].items():
        q=data["ordinary_099_projection_evidence"]
        case=json.loads(Path(q["source_registration"]["path"]).read_bytes())["cases"][q["case"]]
        source_doc=q["source_pose_native"]["blend"]
        assert pin(Path(source_doc["path"]))==source_doc
        bpy.ops.wm.open_mainfile(filepath=source_doc["path"],load_ui=False)
        scene=bpy.context.scene
        obj=scene.objects[case["object_name"]]
        frame=data["views"]["front"]["time_rendered_native"]
        orig=picture(Path(frame["before"]["path"]))
        new=picture(Path(frame["eligible_prediction"]["path"]))
        ref=picture(Path(frame["registered_same_studio_reference"]["path"]))
        reversed_col=picture(Path(frame["adverse"]["path"]))
        b=q["registered_selected_front_box"]
        mask=np.any(orig!=new,axis=2)
        mask[b["y1"]:b["y2"],b["x1"]:b["x2"]]=False
        change=np.abs(orig.astype(np.int16)-new).max(2)
        work=sorted([(int(x),int(y)) for y,x in np.argwhere(mask)],key=lambda xy:(-change[xy[1],xy[0]],xy[1],xy[0]))
        outcome={}
        for x,y in work:
            status,rows=native_rays(scene,obj,case["views"]["front"],x,y,
                                  set(q["native_allowed_faces"]),set(q["registered_hard_protection"]))
            stat=outcome.setdefault(status,{"n":0,"example":None})
            stat["n"]+=1
            if stat["example"] is None:
                stat["example"]={"xy":[x,y],"source_RGB":orig[y,x].tolist(),"trial_RGB":new[y,x].tolist(),
                                 "registered_reference_RGB":ref[y,x].tolist(),"reverse_RGB":reversed_col[y,x].tolist(),
                                 "original_unchanged_native_five_point_bindings":rows}
        assert sum(group["n"] for group in outcome.values())==len(work)
        result[label]={"world_first_samples_per_class":outcome,"actual_changed_outside_pixels":len(work),
                       "source":source_doc,"candidate_reference_images":frame}
    save(output,{"trace":result,"scope":"Five explicit sample rays only. Hard-protected surface entities are distinct from all unlicensed or unsampled skin.",
                 "signed_studio_oracle_reference":pin(scoring),"wall_s":time.perf_counter()-started,"pid":os.getpid()})


if __name__=="__main__":
    trace(*[Path(x).resolve() for x in sys.argv[sys.argv.index("--")+1:]])
