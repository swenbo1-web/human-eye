"""Freeze broad angle-edit rights from public anatomy and actual first source."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/shading")
OLD = ROOT.parent.with_name("M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072")
WIND = ROOT.parent.with_name("M6-PLUGIN-COARSE-EYE-CAUSE-071") / "wind/public/APPROVED.json"
PUBLIC = {"face": OLD / "independent/fixture_001/public/APPROVED.json",
          "healthy": OLD / "independent/negative_001/HEALTHY_APPROVED.json",
          "light": OLD / "independent/negative_001/LIGHT_APPROVED.json", "wind": WIND}
RULE = {"horizontal_eye_extension_fraction":.1,"eyelid_keepout_below_lowest_canthus_fraction":.16,
        "editable_depth_below_lowest_canthus_fraction":.42,
        "same_skin_qualification":"vertex strictly in projective strip and all incident polygons in registered skin materials",
        "same_setup_for_positive_and_healthy_light_controls":True,"wind_write_authorized":False}


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x",encoding="utf8",newline="\n") as f:
        json.dump(value,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write("\n")


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle,"sha256").hexdigest()
    return {"path":str(path),"sha256":digest,"bytes":path.stat().st_size}


def view(config, role):
    item = config["cameras"][role]
    matrix = np.asarray(item["world_camera"])
    pos,up,back = matrix[:3,3],matrix[:3,1],matrix[:3,2]
    return {"position":pos.tolist(),"target":(pos-.5*back).tolist(),"up":up.tolist(),"back":back.tolist(),
            "scale":item["scale"],"crop":None}


def build(lane,approved):
    call = {key:approved[key] for key in ("object_name","frame","units_m","skin_material_slots","eyes","cameras")}
    call["arm"] = "rules"
    source = pin(approved["asset"]["path"])
    assert source == approved["asset"]
    bpy.ops.wm.open_mainfile(filepath=source["path"],load_ui=False,use_scripts=False)
    scene = bpy.context.scene
    assert [scene.frame_current,scene.frame_subframe]==call["frame"] and scene.unit_settings.scale_length==call["units_m"]
    obj = scene.objects[call["object_name"]]
    assert obj.type=="MESH" and not obj.modifiers
    mat = np.array(obj.matrix_world)
    point = np.asarray([tuple(v.co) for v in obj.data.vertices]) @ mat[:3,:3].T + mat[:3,3]
    photo = call["cameras"]["front"]
    camera = np.asarray(photo["world_camera"])
    size = photo["full_resolution"][0]
    relative = point-camera[:3,3]
    px = (relative @ camera[:3,0]/photo["scale"]+.5)*size
    py = (.5-relative @ camera[:3,1]/photo["scale"])*size
    skin = np.ones(len(point),dtype=bool)
    slots = set(call["skin_material_slots"])
    for polygon in obj.data.polygons:
        if polygon.material_index not in slots or not polygon.use_smooth:
            skin[list(polygon.vertices)] = False
    inside = np.zeros(len(point),dtype=bool)
    lids = np.zeros(len(point),dtype=bool)
    for eye in call["eyes"].values():
        a,b = sorted(eye)
        width = b[0]-a[0]
        lower = max(a[1],b[1])
        parallel = ((px > a[0]-RULE["horizontal_eye_extension_fraction"]*width)
                    & (px < b[0]+RULE["horizontal_eye_extension_fraction"]*width))
        protected_end = lower+RULE["eyelid_keepout_below_lowest_canthus_fraction"]*width
        bottom = lower+RULE["editable_depth_below_lowest_canthus_fraction"]*width
        inside |= parallel & (py>protected_end) & (py<bottom)
        lids |= parallel & (py>=min(a[1],b[1])-.1*width) & (py<=protected_end)
    permission = np.flatnonzero(inside & skin & ~lids).tolist() if lane!="wind" else []
    registration = {"object_name":obj.name,"matrix_world":mat.tolist(),"units_m":call["units_m"],
                    "frame":call["frame"],"visibility_ray":{"max_distance_world":.9},
                    "transition_vertices":permission,"hard_regions":{"lid_and_eye_orbit":np.flatnonzero(lids).tolist()}}
    visual = {"views":{"front":view(call,"front"),"target_angle":view(call,"oblique"),"portrait":view(call,"front")},
              "size":size,"coarse_current_scene":True}
    assert pin(source["path"]) == source
    return {"asset":source,"registration":registration,"visual":visual,
            "automatic":{"automatic":call,"writable":lane!="wind"},
            "public_source":pin(PUBLIC[lane]),"broad_vertices":len(permission)}


if __name__ == "__main__":
    folder = ROOT/sys.argv[sys.argv.index("--")+1]
    folder.mkdir(parents=True,exist_ok=False)
    write(folder/"BROAD_RULE.json",RULE)
    cases = {lane:build(lane,read(source)) for lane,source in PUBLIC.items()}
    assert all(cases[name]["registration"]==cases["face"]["registration"] for name in ("healthy","light"))
    assert cases["face"]["broad_vertices"]>18
    write(folder/"INPUTS.json",{"cases":cases,"predeclared_scope":pin(folder/"BROAD_RULE.json")})
