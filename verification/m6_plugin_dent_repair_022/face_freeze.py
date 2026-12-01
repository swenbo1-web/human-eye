"""Freeze two opaque 018 Face inputs and their public current-surface registration."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
from subprocess import CREATE_NO_WINDOW, Popen, STDOUT, TimeoutExpired
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from hashlib import file_digest

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-REPAIR-022").resolve()
ROOT = RAW / "fixture_face"
ORIGINAL = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/face/public_002")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
BLENDER_SHA256 = "284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb"
CASES = {"damaged":"t4a93f6c8d217", "normal":"t8e17b04f25ca"}
LOCK = "b99cd7c5b78226a099b6ac55cc75cbd8b05d8e42:docs/M6_PLUGIN_DENT_REPAIR_022_TASK.md"


def pin(file):
    file = Path(file).resolve(strict=True)
    with file.open("rb") as f:
        sha = file_digest(f,"sha256").hexdigest()
    return {"path":str(file),"sha256":sha,"bytes":file.stat().st_size}


def get(file):
    return json.loads(Path(file).read_bytes())


def save(file, values):
    with Path(file).open("x", encoding="utf8", newline="\n") as f:
        json.dump(values,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write("\n")
    return pin(file)


def require(value, message):
    if not value:
        raise ValueError(message)


def copy(source, target):
    path = Path(source["path"]).resolve(strict=True)
    require(pin(path)==source and not target.exists(), "Face source pin changed or destination exists")
    shutil.copyfile(path,target)
    out = pin(target)
    require(out["sha256"]==source["sha256"], "Copied Face bytes changed")
    return out


def run(folder, source, op, **args):
    """Launch a factory native read in one reaped isolated background process."""
    fixed_binary=pin(BLENDER)
    require(fixed_binary["sha256"]==BLENDER_SHA256, "Face native Blender binary differs")
    folder=folder.resolve()
    source=Path(source).resolve(strict=True)
    require(folder.is_relative_to(ROOT) and source.is_relative_to(RAW), "Unscoped Face native run")
    folder.mkdir(parents=True,exist_ok=False)
    description={"input":pin(source),"object_name":"Subject","op":op,"owned_root":str(RAW),**args}
    request=folder/"REQUEST.json"
    save(request,description)
    cmd=[str(BLENDER),"--background","--factory-startup","--disable-autoexec","-t","2",
         str(source),"--python-exit-code","43","--python",str(HERE/"face_native.py"),"--",str(request)]
    began=perf_counter_ns()
    out=folder/"BLENDER.log"
    with TemporaryDirectory(prefix="isolated_blender_",dir=folder) as profile, out.open("xb") as log:
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
        for name in ("APPDATA","LOCALAPPDATA","BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS",
                     "BLENDER_USER_DATAFILES","BLENDER_USER_EXTENSIONS","TMP","TEMP"):
            destination=Path(profile)/name.lower()
            destination.mkdir()
            env[name]=str(destination)
        child=Popen(cmd,cwd=folder,env=env,stdin=None,stdout=log,stderr=STDOUT,creationflags=CREATE_NO_WINDOW)
        forced=False
        try:
            child.wait(timeout=35)
        except TimeoutExpired:
            forced=True
            child.kill()
            child.wait(timeout=8)
    lifecycle={"argv":cmd,"pid":child.pid,"exit_code":child.returncode,"forced":forced,
               "process_reaped":child.poll() is not None,"profile_removed":not Path(profile).exists(),
               "parent_wall_ns":perf_counter_ns()-began,"log":pin(out),"blender":fixed_binary,
               "native_script":pin(HERE/"face_native.py"),"request":pin(request)}
    receipt=save(folder/"PROCESS.json",lifecycle)
    require(not forced and not child.returncode, f"Face native qualification failed; see {out}")
    result=get(folder/"NATIVE.json")
    require(result["pid"]==child.pid and result["file"]==description["input"]==pin(source)
            and result["original_file_unchanged"],"Face native process or input identity changed")
    return result,receipt


def freeze():
    public=get(ORIGINAL/"PUBLIC.json")
    states={row["id"]:row for row in public["slots"]}
    damaged=states[CASES["damaged"]]
    normal=states[CASES["normal"]]
    require(all(damaged[k]==normal[k] for k in ("camera","views","pixels","subject_name")),
            "Face role changed the historical viewing registration")
    require(damaged["pixels"][4]==[400,232] and damaged["subject_name"]=="Subject",
            "Frozen 018 central camera pixel changed")
    guide=damaged["guide"]
    require(guide==pin(guide["path"]), "Face received public guide differs")
    # These marks are drawn on the allowed public guide. Coordinates are pixels
    # in that frame, without reading the private ideal surface or effect labels.
    mark={"guide":guide,"annotation_source":"Manually marked the lower eyelid ridge and opposite eye from the damaged 018 public guide (600 x 600). The center is the middle of the documented 3 x 3 sample patch.",
          "anchor_pixel":damaged["pixels"][4],
          "lower_lid_polyline":[[354,229],[367,239],[384,247],[400,250],[416,249],[432,244],[445,235]],
          "lower_lid_band_halfwidth_px":3,
          "contralateral_eye_box":[145,186,267,263],
          "allowed_transition_box":[351,193,451,275],
          "max_radius_m":0.0085,"radius_basis":"The one predeclared upper local radius allowed by the shared 021 control mapping; selected without measuring the hidden damage mask.",
          "guide_used_for_private_score":False}
    # Both variants use this one public framing. Tune neither by comparing them.
    width,height=damaged["camera"]["resolution"]
    scale=damaged["camera"]["ortho_scale"]
    ox,oy,oz=(r[3] for r in damaged["camera"]["matrix_world"][:3])
    x,y=mark["anchor_pixel"]
    locus=[ox+(x-width/2)*scale/width,oy+(height/2-y)*scale/height,oz-.6]
    view={"size":1024,"views": {
        "front":{"target":locus,"back":[0.,0.,1.],"up":[0.,1.,0.],"scale":.093,"crop":[308,340,716,700]},
        "target_angle":{"target":locus,"back":[.32,.025,1.],"up":[0.,1.,0.],"scale":.093,"crop":[308,340,716,700]},
        "portrait":{"target":[ox,oy,oz-.6],"back":[0.,0.,1.],"up":[0.,1.,0.],"scale":.184,"crop":None},
    }}
    public_mark=save(ROOT/"MARKS.json",mark)
    visual=save(ROOT/"VISUAL.json",view)
    design={"contract":LOCK,"source_family":"018 DATA001 Sumner/Popovic Face from the previously pinned author archive",
            "public_selection":pin(ORIGINAL/"PUBLIC.json"),"visible_mark":public_mark,"common_visual":visual,
            "setup_only_inside_original_current_file_and_public_guide":True,
            "selected_fixed_cases":{key:states[slot]["current_blend"] for key,slot in CASES.items()},
            "joint_hard_protection":["lower_lid","contralateral_eye"],
            "product_sees_only_case_current":{"reference_blend":False,"paired_other_case":False,"hidden_damage_rows":False},
            "planned_score":{"truth":"independently reopened 018 approved normal; only scorer may read it",
               "damage_domain":"solved solely in private by exact moved native positions in source topology",
               "predeclared_metrics":["full native correspondence","damage L2 RMS and L-infinity in mm relative to approved positions",
                   "projected outward overshoot above 0.001 mm + 3D perpendicular error, with counts",
                   "count and maximum displacement above 0.001 mm in source-normal and hard regions",
                   "stayed or staged normal control","diagnostic centroid plus support-size and field difference against old fixed lift",
                   "actual saved readback plus actual product proof of contact, flip and file state"]}}
    lock=save(ROOT/"FROZEN_DESIGN.json",design)
    outcomes={}
    for key,slot in CASES.items():
        where=ROOT/key
        where.mkdir(exist_ok=False)
        copied=copy(states[slot]["current_blend"],where/"input.blend")
        report,process=run(where/"native_registration",where/"input.blend","register",camera=damaged["camera"],mark=mark)
        require((report["vertex_count"],report["triangles"],report["unit_m"],report["frame"])==(29299,57836,1.0,[1,0.0]),
                "018 Face identity, pose or metre units changed")
        reg=save(where/"REGISTRATION.json",report["registration"])
        outcomes[key]={"asset":copied,"registration":reg,"native":pin(where/"native_registration/NATIVE.json"),
                       "process":process,"qualification":report["qualification"]}
    d,n=(get(row["registration"]["path"]) for row in outcomes.values())
    require(all(d[k]==n[k] for k in ("object_name","source_triangle","source_polygon","source_vertices",
                    "source_corner_loops","hard_regions","transition_vertices","max_radius_m","units_m","frame")),
            "Registered Face native support or protected membership differs between paired roles")
    done=save(ROOT/"QUALIFIED.json",{"status":"pass","protocol":lock,"cases":outcomes,"visual":visual,
              "matching_faces_and_scope":True,"private_reference_opened":False})
    print(done)


if __name__=="__main__":
    ROOT.mkdir(parents=True,exist_ok=True)
    freeze()
