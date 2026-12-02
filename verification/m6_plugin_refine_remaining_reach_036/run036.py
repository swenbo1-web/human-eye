"""Preregister and run the paired ordinary Blender and plugin receipts for 036."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_after_stroke_visibility_034"))
import run034 as old

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-REMAINING-REACH-036")
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034")
SESSION = "local-refine-036"
BASELINE = "08597d92e7e4b5e1033a98318ae580b6da2a80e4"
ORIGINAL = "777585174c472f96b1c3aa6bce36dd1b7433e851"
DESIGN = "aa06ff1dc946ed0d80301b9ce4a0f2d848d879bf"
CONTRACT = DESIGN+":docs/M6_PLUGIN_REFINE_REMAINING_REACH_036_TASK.md"
FREEZE = ROOT/"intake/FROZEN.json"
read,put,pin,checked,need = old.read,old.put,old.pin,old.checked,old.need
live,ask = old.live,old.ask
prior_flow = old.flow
PRIMARY = (("face","open"),("richie","open"),("face","fixed_on_trial_ray"),("richie","fixed_on_trial_ray"))
REGRESSION = (("face","point_only"),("richie","point_only"),("face","wrong_layer"))
TIMED = ("TRANSITION_READ","ACTUAL_TRANSITION_PREVIEW","READ_ASSIST_SUMMARY","REPEAT_ASSIST_SUMMARY","READ_DETECTION_POINTS")


def freeze():
    blob=subprocess.check_output(["git","rev-parse",CONTRACT],cwd=HERE.parents[1],text=True).strip()
    need(blob=="1ad3e28de48444c69dcb2f76b4719c5d97c99c71","Frozen 036 contract differs")
    docs={c:pin(PRIOR/"engineering/candidate_001"/(c+"_open")/"STAGE.json") for c in old.FAMILIES}
    intake=FREEZE.parent
    intake.mkdir(parents=True,exist_ok=False)
    put(FREEZE,{"cycle":ROOT.name,"contract":CONTRACT,"contract_blob":blob,"original_product":ORIGINAL,"implementation_start":BASELINE,
                "actual_034_sources":docs,"unchanged_identity":pin(PRIOR/"RAW_INVENTORY.json"),
                "stationary_034_foreground":pin(PRIOR/"fixtures_001/FROZEN.json"),"primary_arms":{"A":"stock","B":"candidate"},
                "primary":PRIMARY,"targeted_candidate":REGRESSION,
                "fixed_control_rule":"Wind/no authorized reference and saved historical are independently bound ordinary read controls. Use actual control assets or their matched immutable receipts.",
                "cost":{"ordinary_timed_calls":TIMED,"max_additional_utf8_structured_reply_bytes":2048,
                        "maximum_computation_wall_ns":100000000,
                        "matched_absolute_overhead_cap_ns":2000000000,"matched_relative_overhead_cap":.25,
                        "complete_window_rule":"Each ordinary clear case sum of the stated matched calls may grow by max(2 seconds, 25 percent); individual observations, no performance ranking.",
                        "native_captures_added":0,"native_solves_added":0,"renders_added":0,"writes_added":0},
                "models":0,"deployment":False})


def positive(client,leaf,owner,row,reg,fixture,variant):
    if variant!="open":
        return prior_flow(client,leaf,owner,row,reg,fixture,variant)
    old.record(owner,leaf,fixture,"capture","ORIGINAL_NATIVE")
    active=old.qualified_medium(client,leaf,row,reg)
    old.record(owner,leaf,fixture,"capture","SELECTED_MEDIUM")
    medium=active["preview"]
    before_review=live.ok(ask(client,leaf,"REVIEW_MEDIUM_BEFORE_TRIAL","review",
                    preview_ref=medium["preview_ref"],detection_detail="points"),"reviewed")
    measured=live.ok(ask(client,leaf,"TRANSITION_READ","measure_transition",
              **live.parameters(active,row),completion="center_and_transition"),"measured")
    preview=live.ok(ask(client,leaf,"ACTUAL_TRANSITION_PREVIEW","preview_transition",
              **live.parameters(active,row),completion="center_and_transition"),"previewed")
    old.record(owner,leaf,fixture,"capture","ACTUAL_TRIAL")
    for key in ("READ_ASSIST_SUMMARY","REPEAT_ASSIST_SUMMARY"):
        summary=live.ok(ask(client,leaf,key,"review",preview_ref=preview["preview_ref"]),"reviewed")
        need(summary["evaluated_geometry_sha256"]==preview["evaluated_geometry_sha256"],"Read changed preview identity")
    review=live.ok(ask(client,leaf,"READ_DETECTION_POINTS","review",
                      preview_ref=preview["preview_ref"],detection_detail="points"),"reviewed")
    saved=old.edit_and_save(client,leaf,row,active,preview,review,variant)
    return {**saved,"measure":measured,"before_review":before_review}


def configure():
    old.ROOT,old.SESSION,old.CONTRACT=ROOT,SESSION,CONTRACT
    old.flow=positive


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("mode",choices=("freeze","export","main","regression"))
    args.add_argument("--directory",default="stock",choices=("stock","candidate","candidate_compact"))
    args.add_argument("--generation")
    args.add_argument("--commit",default=ORIGINAL)
    config=args.parse_args()
    configure()
    if config.mode=="freeze":
        freeze()
    elif config.mode=="export":
        checked(pin(FREEZE))
        old.select(config.directory).stage_source(config.commit)
    else:
        rows=PRIMARY if config.mode=="main" else REGRESSION
        old.execute(config.generation,config.directory,rows,regression=config.mode=="regression")
