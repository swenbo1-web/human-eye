"""Freeze the independent 032 engineering/scoped-detector model release gate."""
from __future__ import annotations

import argparse
from pathlib import Path

import run032 as run

ROOT=run.ROOT
read,put,pin,need=run.read,run.put,run.pin,run.need
ENGINE=ROOT/"engineering/candidate_002"
SCORE=ROOT/"scoring"
CONTROLS={"face_wrong_layer":"wrong_layer_refused","face_no_reference":"missing_reference_preserved",
          "face_external":"external_edit_refused","face_revert":"reverted_qualified",
          "face_occluded":"occluded_point_unknown"}
SLOTS=("STRICT_READ","STRICT_WRITE_ATTEMPT","TRANSITION_READ","ACTUAL_TRANSITION_PREVIEW",
       "READ_DETECTION_POINTS","DIRECT_COMMIT_WITHOUT_PHOTOS","COMPLETE_WIRE","CLOSEUP_WIRE",
       "SAME_DRAFT_AFTER_PHOTOS","SELECTED_AND_SAVED","PRODUCT_VERIFY_REOPEN")


def clocks(leaf):
    results={}
    for name in SLOTS:
        file=leaf/(name+".json")
        if not file.exists():
            continue
        packet=read(file)
        clock=packet["clock"]
        body=packet["result"]
        results[name]={"mcp_full_ns":clock["received_ns"]-clock["start_ns"],
                       "tx_bytes":clock["tx_bytes"],"rx_bytes":clock["rx_bytes"],"receipt":pin(file),
                       "status":body.get("status")}
        if "transition_detection" in body:
            results[name]["native_detector_ns"]=body["transition_detection"]["work"]["actual_read_wall_ns"]
        if "transition" in body:
            results[name]["nested_solver_ns"]=body["transition"]["solve_wall_ns"]
        if "work" in body:
            results[name]["nested_render"]=body["work"]
    return results


def one_case(name,center_control,corrected):
    leaf=ENGINE/name
    endpoint=read(leaf/"RESULT.json")
    grade=SCORE/(name+"_quality")/"QUALITY.json"
    optical=SCORE/(name+"_candidate_visual")/"RESULT.json"
    detector=SCORE/("DETECTION_"+name+("_002" if corrected else "")+".json")
    quality,visual,science=(read(p) for p in (grade,optical,detector))
    proof=read(leaf/"PRODUCT_REOPEN.json")
    controls=read(center_control)
    draft=read(leaf/"STAGE.json")
    limits=quality["gates"]
    passed=(endpoint["status"]=="saved_verified" and optical.is_file() and visual["status"]=="verified"
            and science["status"]=="pass" and limits["center_within_0.02mm"] and limits["geometry_limits_pass"]
            and limits["center_only_compared_from_reopened_native"] and limits["center_only_matches_control_bitwise"]
            and (name!="face" or limits["face_shape_margins_met"])
            and proof["verified"] and controls["status"]=="verified")
    return {"case":name,"status":"pass" if passed else "fail","quality":pin(grade),"photos":pin(optical),
            "scoped_detection":pin(detector),"center_only":pin(center_control),"reopen":pin(leaf/"PRODUCT_REOPEN.json"),
            "ordinary":pin(leaf/"RESULT.json"),"editable_file":endpoint["delivery"],"clocks":clocks(leaf),
            "view_hashes":{view:{role:item["sha256"] for role,item in actual["images"].items()}
                           for view,actual in draft["views"].items()}}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--face",type=Path,required=True)
    cli.add_argument("--richie",type=Path)
    cli.add_argument("--corrected",action="store_true")
    args=cli.parse_args()
    run.select("B")
    controls={name:pin(ENGINE/name/"RESULT.json") for name in CONTROLS}
    control_pass=all(read(ENGINE/name/"RESULT.json")["status"]==status for name,status in CONTROLS.items())
    external=SCORE/("ACTUAL_OUTSIDE_MOTION_002.json" if args.corrected else "ACTUAL_OUTSIDE_MOTION.json")
    controls["actual_outside_point_found_on_same_native_arrays"]=pin(external)
    control_pass &= (read(external)["status"]=="pass" and read(external)["candidate_reused"]==run.product_pin("B"))
    cases={"face":one_case("face",args.face,args.corrected)}
    if args.richie:
        cases["richie"]=one_case("richie",args.richie,args.corrected)
    output=ROOT/("ENGINEERING_RESULT_002.json" if args.corrected else "ENGINEERING_RESULT.json")
    put(output,{"candidate":run.product_pin("B"),"baseline":run.product_pin("A"),
         "authority":pin(run.AUTHORITY),"cases":cases,"controls":controls,"controls_pass":control_pass,
         **({"prior_summary":pin(ROOT/"ENGINEERING_RESULT.json"),
             "correction":"Read the detector archive identity explicitly and separate protected vs other outside witnesses."}
            if args.corrected else {}),
         "model_sessions":0,"parent_attempt":pin(ROOT/"engineering/candidate_001/RESULT.json")})
