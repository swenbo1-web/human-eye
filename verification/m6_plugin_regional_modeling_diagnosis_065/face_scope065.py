"""Freeze broad cameras and anatomy from actual public frontal material views only."""
from itertools import product
from pathlib import Path
import json

import numpy as np

from face_intake065 import ROOT,DATA,pin,dump


PUBLIC=ROOT/"intake"
BROAD_WIND={
    "crop":[241,306,426,446],"midline_x":332.5,"skin_materials":["Material 01","Material 05"],
    "protected_rects":[
        {"anatomy":"screen_left_eye_and_lid_edges","rect":[247,317,314,352]},
        {"anatomy":"screen_right_eye_and_lid_edges","rect":[345,316,409,353]},
        {"anatomy":"nasal_bridge","rect":[311,320,350,378]},
        {"anatomy":"nose_tip_and_alae","rect":[298,371,367,399]},
        {"anatomy":"lips_and_mouth_opening","rect":[287,401,369,438]},
        {"anatomy":"natural_screen_left_nasolabial_fold","rect":[285,375,306,413]},
        {"anatomy":"natural_screen_right_nasolabial_fold","rect":[356,376,383,416]},
    ],
}
BROAD_FACE={
    "crop":[117,164,584,516],"midline_x":353.5,"skin_materials":["Material 01"],
    "protected_rects":[
        {"anatomy":"screen_left_eye_and_lid_edges","rect":[167,179,329,287]},
        {"anatomy":"screen_right_eye_and_lid_edges","rect":[385,176,541,288]},
        {"anatomy":"nasal_bridge","rect":[320,218,397,356]},
        {"anatomy":"nose_tip_and_alae","rect":[281,353,441,423]},
        {"anatomy":"lips_and_mouth_opening","rect":[251,469,467,540]},
        {"anatomy":"natural_screen_left_nasolabial_fold","rect":[258,382,286,467]},
        {"anatomy":"natural_screen_right_nasolabial_fold","rect":[441,388,475,468]},
    ],
}


def read(path):
    return json.loads(path.read_bytes())


def world_box(capture,settings):
    pose=np.array(settings["camera_matrix"])
    origin=pose[:3,3]
    rad=pose[:3,:3]
    size=settings["resolution"]
    pixel_factor=settings["orthographic_scale"]/max(size)
    low,high=capture["pose"]["world_bbox"]
    corners=np.array(list(product(*[(lo,hi) for lo,hi in zip(low,high)])))
    depth=(corners-origin)@rad[:,2]
    x0,y0,x1,y1=settings["crop"]
    values=[]
    for a,b,z in product((x0,x1),(y0,y1),(min(depth)-.001,max(depth)+.001)):
        values.append(origin+rad@np.array([(a-size[0]/2)*pixel_factor,(size[1]/2-b)*pixel_factor,z]))
    unit_m=capture["pose"]["units_m"]
    return {"min":(np.min(values,axis=0)*unit_m).tolist(),"max":(np.max(values,axis=0)*unit_m).tolist()}


def freeze():
    output=PUBLIC/"FROZEN_CASES_001.json"
    protected_public={"fengchi":read(PUBLIC/"broad_003/fengchi/RESULT.json"),
                      "face_current":read(PUBLIC/"broad_003/face_current/RESULT.json")}
    cases={}
    for ident,role,key in (("fengchi_v21_face","fengchi","pos_x"),("controlled_face_current","face_current","front"),
                            ("controlled_face_normal","face_normal","front"),("controlled_face_lighting","lighting_only","front")):
        is_fengchi=role=="fengchi"
        anatomical=protected_public["fengchi" if is_fengchi else "face_current"]
        image=anatomical["images"][key]
        settings={**(BROAD_WIND if is_fengchi else BROAD_FACE),"camera_matrix":image["matrix_world"],
                  "orthographic_scale":image["orthographic_scale"],"resolution":image["resolution"],
                  "view_source":"manual_public_broad_face_selection_no_m4_live_handoff"}
        intake=read(PUBLIC/"broad_002"/role/"RESULT.json")
        source=pin(DATA[role])
        if source["sha256"]!=intake["source_sha256"] or intake["pose"]["object"]!=anatomical["pose"]["object"]:
            raise ValueError("Public source identification changed")
        cases[ident]={"case":{"kind":"face","object_name":intake["pose"]["object"],"settings":settings},
                      "asset":source,"world_box_m":world_box(intake,settings),
                      "broad_image":intake["images"][key]["image"],"native_frame":intake["pose"]["frame"],
                      "anatomical_context_image":image["neutral_visual_protection_only"],"write_permission":None,
                      "selection_basis":"face, both visible eyes and broad cheeks; conservative anatomical exclusions; not a prior lesion mask"}
    if cases["controlled_face_normal"]["asset"]!=cases["controlled_face_lighting"]["asset"]:
        raise ValueError("Lighting-only control changed native source")
    dump(output,cases)
    print(pin(output),flush=True)


if __name__=="__main__":
    freeze()
