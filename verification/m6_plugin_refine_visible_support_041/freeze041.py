"""Freeze the 041 samples, original poses and independent comparison lineage."""
from pathlib import Path
import json
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_occluded_face_040"))
import run040 as prior

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041")
OLD=ROOT.with_name("M6-PLUGIN-REFINE-OCCLUDED-FACE-040")
DESIGN="be90d730521a80fe7b7e0ae9086d85578255965b"
CONTRACT=DESIGN+":docs/M6_PLUGIN_REFINE_VISIBLE_SUPPORT_041_TASK.md"
BLOB="966f6996bf690be7d904f86dd4fd559b674f5a17"
PARENT="cc2e54e3f08aad316b4455a6ab7424b4dfbf843d"
A="ec6fc5aae1b78155a55936e7b96c47f2b503f63c"
SESSION="local-refine-041"
FROZEN=ROOT/"intake/FROZEN.json"
SAMPLES={
    "wind_open_subtle":("wind","open","subtle"),
    "wind_open_light":("wind","open","light"),
    "face_open_subtle":("face","open","subtle"),
    "face_behind_subtle":("face","behind","subtle"),
    "wind_front_subtle":("wind","front","subtle"),
    "face_front_subtle":("face","front","subtle"),
    "wind_behind_subtle":("wind","behind","subtle"),
    "wind_still_subtle":("wind","still","subtle"),
}
NEGATIVES=("same_object_unregistered","center_dependency","scene_generation_changed",
           "unlicensed_layer","readonly","cross_session","direct_save_before_trial",
           "reused_plan","retained_good_draft","external_edit_after_trial")
read,put,pin,checked,need,now=prior.read,prior.put,prior.pin,prior.checked,prior.need,prior.now


def git(cmd):
    return subprocess.check_output(["git",*cmd],cwd=HERE.parents[1])


def archived_case(case, arm):
    family,condition,dose=SAMPLES[case]
    lane=("candidate_001" if arm=="A" else "baseline_front_001" if condition=="front" else
          "baseline_still_001" if condition=="still" else "baseline_controls_001")
    return OLD/"engineering"/lane/case


def freeze():
    need(git(["rev-parse",CONTRACT]).decode().strip()==BLOB,"Frozen contract does not match Git")
    before=read(OLD/"intake/FROZEN.json")
    emit=FROZEN.parent
    emit.mkdir(exist_ok=False,parents=True)
    comparison={}
    for case, (family,mode,strength) in SAMPLES.items():
        comparison[case]={arm:pin(archived_case(case,arm)/"CASE.json") for arm in ("A","original")}
    for name in ("PANELS.json","STILL_FIXED.json"):
        (emit/name).write_bytes((OLD/"intake"/name).read_bytes())
    put(FROZEN,{"cycle":ROOT.name,"contract":CONTRACT,"contract_blob":BLOB,"parent":PARENT,"strict_product":A,
                "assets":before["assets"],"registered_fixture":before["registered_fixture"],
                "archive":comparison,"slots":SAMPLES,"order":list(SAMPLES),"negative_order":NEGATIVES,
                "limits":before["limits"],"sag_comparison_error_mm":.008,
                "work_rule":"Reuse 040 finite registered projection, original tolerance/working limits and native deadline",
                "restore_rule":"Read-only plans never consume trials; opt-in preview and save use native trial limits and old lifecycles",
                "output_rule":"Actual engineering copies only after protection/safety/native geometry checks",
                "model_sessions":0,"training":0,"new_paid_api_calls":0,"deployment":False})


if __name__=="__main__":
    freeze()
