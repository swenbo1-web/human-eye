"""Freeze 052 center, section points, V22 support and independently held-out rows."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
RUN = Path("D:/HumanEye/runs")
ROOT = RUN/"M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/method/wind_001"
HISTORY_COMMIT = "d964a77e"
HISTORY_ASSET = "verification/m6_eye_damage_067_review/HISTORY.json"


def show(revision,path):
    return json.loads(subprocess.check_output(["git","show",f"{revision}:{path}"],cwd=HERE.parents[2]))


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as stream:
        return {"path":str(path),"sha256":hashlib.file_digest(stream,"sha256").hexdigest(),"bytes":path.stat().st_size}


def put(path,data):
    with path.open("x",encoding="utf8") as out:
        json.dump(data,out,indent=2,allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    ROOT.mkdir(parents=True,exist_ok=False)
    start = perf_counter_ns()
    registration = RUN/"M6-PLUGIN-DENT-REPAIR-022/fixture_wind/REGISTRATION.json"
    baseline = RUN/"M6-PLUGIN-REFINE-OPPOSITE-EYE-048"
    frozen = baseline/"registration/BASE_POINTS.json"
    raw_native = baseline/"native/base/NATIVE.npz"
    old = RUN/"M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/COLD_BALANCED/NATIVE.npz"
    proof = read(registration)
    half = read(frozen)["target"][6]
    with np.load(raw_native,allow_pickle=False) as base, np.load(old,allow_pickle=False) as draft:
        if not np.array_equal(base["triangles"],draft["triangles"]):
            raise ValueError("052 original native faces are not aligned")
        size = np.linalg.norm(draft["world"]-base["world"],axis=1)*1000.
        center_verts = np.asarray(proof["source_vertices"])
        old_center = float(np.array(proof["barycentric"]) @ draft["world"][center_verts,0])*1000.
        base_center = float(np.array(proof["barycentric"]) @ base["world"][center_verts,0])*1000.
        original_face = base["triangles"]
        rows = []
        for col in (7,21,2,26):
            entry = half[col]
            if entry["status"]!="measured" or entry["front"]["material"] != 4:
                raise ValueError("Published guide is not on the enrolled V21 material")
            physical = entry["front"]
            row = int(physical["row"])
            rows.append({"offset_mm":[(col-14)*.25,0.],"triangle":row,"barycentric":physical["barycentric"],
                         "triangle_vertices":original_face[row].tolist(),
                         "original_world":physical["world"],"source_polygon":physical["polygon"]})
    sources = [pin(path) for path in (registration,frozen,raw_native,old,HERE/"FROZEN_WIND_GUIDE.md")]
    release = show(HISTORY_COMMIT,HISTORY_ASSET)["refined_v22"]
    native = Path(release["file"])
    if pin(native)["sha256"] != release["file_sha256"]:
        raise ValueError("V22 bytes changed from the independent inventory")
    inputs = ROOT/"V22_INPUT.blend"
    shutil.copyfile(native,inputs)
    public_plan = ROOT/"V22_JOB.json"
    put(public_plan,{"section":rows,"source_object":proof["object_name"],"sha256":release["file_sha256"]})
    command = ["D:/Tools/blender5.2/blender.exe","-b","--factory-startup","--disable-autoexec",str(inputs),
               "--python-exit-code","1","--python",str(HERE/"read_legacy_wind068.py"),"--",str(public_plan)]
    env = {**os.environ,"BLENDER_USER_RESOURCES":str(ROOT/"profile"),"OMP_NUM_THREADS":"1"}
    with (ROOT/"V22.log").open("xb") as log:
        with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW,cwd=ROOT,env=env) as child:
            put(ROOT/"SPAWN.json",{"pid":child.pid,"argv":command,"started_ns":perf_counter_ns()})
            try:
                status = child.wait(timeout=90)
            except subprocess.TimeoutExpired:
                child.kill()
                status = child.wait(timeout=5)
    if status != 0 or pin(inputs)["sha256"] != release["file_sha256"] or pin(native)["sha256"] != release["file_sha256"]:
        raise ValueError("V22 independent read or custody failed")
    loaded = read(ROOT/"V22_SECTIONS.json")
    if loaded["pose"] != [0,0.0] or loaded["unit_mm_per_source"] != 1000.:
        raise ValueError("Historical shape cannot transfer without pose/unit agreement")
    guide = [{"triangle":proof["source_triangle"],"barycentric":proof["barycentric"],"target_depth_mm":old_center}]
    for sample in loaded["samples"]:
        after = sample["v22_two_view_hits"]
        verified = sample.get("v22_same_projection_verified")
        valid = bool(verified and sample["offset_mm"][0] in (-1.75,1.75))
        target = (after[0]["world"] if valid else sample["original_world"])[0]*1000.
        guide.append({"triangle":sample["triangle"],"barycentric":sample["barycentric"],"target_depth_mm":target})
        sample["source_use"] = "historical_v22_same_projected_skin" if valid else "hold_original_V21_shoulder"
    literal = {"axis_direction":"outward","material":"Material 05","guide_points":guide,
               "center_index":0,"match_total_mm":float(size.sum()),"fixed_vertices":[]}
    put(ROOT/"GUIDE_SHARED.json",literal)
    put(ROOT/"SOURCE_RELEASE.json",{"fixed_sources":sources,"v22":pin(native),"v22_verified":pin(ROOT/"V22_SECTIONS.json"),
                                   "guide":pin(ROOT/"GUIDE_SHARED.json"),"center_goal_mm":old_center-base_center,
                                   "center_source":"actual archived 052 material point","shoulder_rows":loaded["samples"],
                                   "comparison_holdout_mm":{"down":[.5,1.],"outer":[-3.5,3.5]},
                                   "old_total_mm":float(size.sum()),"old_peak_mm":float(size.max()),
                                   "wall_ns":perf_counter_ns()-start})
