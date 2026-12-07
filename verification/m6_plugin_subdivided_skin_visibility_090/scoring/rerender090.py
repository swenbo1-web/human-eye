"""Render the cold-opened exact saved trial and untouched BASE with the issued optics."""
from argparse import ArgumentParser
from collections import defaultdict
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np
from PIL import Image

from rays090 import ROOT, assert_that, checked, pin, read, save


BLENDER=Path("D:/Tools/blender5.2/blender.exe")
FRAME_ROLES={"closeup_before":("before","closeup"),"closeup_preview":("preview","closeup"),
             "portrait_before":("before","portrait"),"portrait_preview":("preview","portrait")}


def optical_match(source,cases):
    groups=defaultdict(list)
    for role,record in cases.items():
        expected=FRAME_ROLES[role][1]
        hits=[]
        for path in source.rglob("RENDER_RESULT.json"):
            result=read(path)
            comparison=result["frames"].get(expected,{})
            if comparison.get("sha256")==record["sha256"]:
                hits.append((path,comparison))
        assert_that(len(hits)==1,f"Exactly one issued frame should explain the child's original generation: {role}")
        ground,frame=hits[0]
        request=ground.with_name("RENDER_REQUEST.json")
        issued=read(request)
        assert_that(issued["appearance_sha256"]==read(ground)["appearance_sha256"] and
                    issued["expected_geometry_sha256"]==read(ground)["geometry_sha256"] and
                    expected in issued["roles"],"Actual original has a different recipe or native geometry")
        state=FRAME_ROLES[role][0]
        keys={k:issued[k] for k in ["config","object","expected_geometry_sha256","appearance_sha256","native_identity","source_gui_pid"]}
        groups[state,json.dumps(keys,sort_keys=True)].append({"role":role,"view":expected,
            "ordinary_original":record,"original_request":pin(request),"original_result":pin(ground),"camera":frame["camera"]})
    return [(state,json.loads(recipe),rows) for (state,recipe),rows in groups.items()]


def render(leaf, files, recipe, views, helper):
    leaf.mkdir(parents=True,exist_ok=False)
    name=leaf/"RENDER_REQUEST.json"
    saved=checked(files)
    data={**recipe,"snapshot_path":str(saved),"snapshot":{k:files[k] for k in ("bytes","sha256")},
          "roles":[row["view"] for row in views],"deadline_ns":perf_counter_ns()+120*10**9}
    save(name,data)
    args=[str(BLENDER),"--background","--factory-startup","--disable-autoexec","-t","2",str(saved),
          "--python-exit-code","21","--python",str(helper),"--",str(name)]
    start=perf_counter_ns()
    with TemporaryDirectory(prefix="independent_profile_",dir=leaf) as temporary:
        private=Path(temporary).resolve(strict=True)
        assert_that(private.is_relative_to(leaf.resolve(strict=True)),"Rerender profile escaped owned output")
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
        for k in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","BLENDER_USER_EXTENSIONS","APPDATA","LOCALAPPDATA","TEMP","TMP"):
            env[k]=str(private)
        with (leaf/"RENDER.log").open("xb") as output:
            job=subprocess.Popen(args,stdout=output,stderr=subprocess.STDOUT,env=env,cwd=leaf,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                job.wait(timeout=120)
            except subprocess.TimeoutExpired:
                job.kill()
                job.wait(timeout=10)
    child={"pid":job.pid,"exit_code":job.returncode,"owned_handle_waited":job.returncode is not None,
           "wall_ns":perf_counter_ns()-start,"helper":pin(helper)}
    save(leaf/"PROCESS.json",child)
    assert_that(job.returncode==0 and pin(saved)==files,"Independent actual renderer failed; its original command is retained")
    result=read(leaf/"RENDER_RESULT.json")
    assert_that(result["pid"]==job.pid!=recipe["source_gui_pid"] and result["appearance_sha256"]==recipe["appearance_sha256"] and
                result["geometry_sha256"]==recipe["expected_geometry_sha256"],"A genuine different Blender read did not recapture the issued geometry")
    evidence={}
    for row in views:
        original=checked(row["ordinary_original"])
        latest=result["frames"][row["view"]]
        a=Image.open(original)
        b=Image.open(checked(latest))
        with a,b:
            expected=np.asarray(a).astype(np.int16)
            rerendered=np.asarray(b).astype(np.int16)
            assert_that(a.mode==b.mode and a.size==b.size and latest["camera"]==row["camera"],
                        "Cold render changed image format or pose")
        delta=np.abs(expected-rerendered)
        evidence[row["role"]]={**row,"reopen_rerender_png":{k:latest[k] for k in ("path","bytes","sha256")},
                               "same_source_geometry_and_camera":True,
                               "byte_identical_to_original":latest["sha256"]==row["ordinary_original"]["sha256"],
                               "pixel_identical_to_original":not delta.any(),"max_abs_pixel_channel_difference":int(delta.max()),
                               "differing_pixels":int(np.count_nonzero((delta>0).any(axis=2))),"dimensions":list(a.size)}
    return {"asset":files,"actual_new_process":pin(leaf/"PROCESS.json"),"request":pin(name),
            "native_result":pin(leaf/"RENDER_RESULT.json"),"actual_pictures":evidence}


def run(slot,out):
    result=read(slot/"RESULT.json")
    actual=result["trial"]
    delivery=actual["delivery"]
    base=result["genuine_original"]
    helpers=read(checked(result["product"]))
    worker=Path(helpers["path"])/"human_eye_plugin/local_refine_visual.py"
    identity=helpers["product"]["identity"]["source_files"]
    worker_pin=next(row["sha256"] for row in identity if row["path"]=="human_eye_plugin/local_refine_visual.py")
    assert_that(pin(worker)["sha256"]==worker_pin,"Independently called renderer differs from the true ordinary release")
    out.mkdir(parents=True,exist_ok=False)
    patches={}
    for i,(state,recipe,requests) in enumerate(optical_match(slot/"delivery/.local_refine_views",actual["images"])):
        patches[str(i)]={"state":state,**render(out/f"{state}_{i}",base if state=="before" else delivery,recipe,requests,worker)}
    score={"slot":pin(slot/"RESULT.json"),"actual_saved_source":delivery,"physical_baseline_source":base,
           "role_processes":patches,"scope":"Independent cold reread and rerender, both original registered view roles per state; no write to the input scenes"}
    save(out/"RERENDER_AUDIT.json",score)
    print(json.dumps(pin(out/"RERENDER_AUDIT.json")))


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--slot",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    v=cli.parse_args()
    assert_that(v.slot.resolve().is_relative_to(ROOT.resolve()) and v.out.resolve().is_relative_to((ROOT/"scoring/cold_render").resolve()),
                "Cold rendering may only use the 090 owned registered results")
    run(v.slot,v.out)
