"""Join the ordinary wire, verified file, and isolated reopened PNG evidence."""
from __future__ import annotations

import argparse
from pathlib import Path

import run031 as run

ROOT=run.ROOT
need, pin, put, read=run.need,run.pin,run.put,run.read
MARKS=("PERIPHERY_MEASURE","REGIONAL_PREVIEW","REGIONAL_REVIEW","COMPLETE_WIRE",
       "DIRECT_COMMIT_WITHOUT_REQUIRED_PHOTOS","MISMATCHED_IMAGE_LOOKUP","PENDING_AFTER_FAILED_VIEW",
       "CLOSEUP_WIRE","REPEAT_VIEW_WIRE","EXPLICIT_RESELECT_AFTER_IMAGES","DROPPED_REPLY",
       "RECOVER_SAME_SAVED_OPERATION","PRODUCT_VERIFY_REOPEN")


def timings(leaf):
    calls={}
    for label in MARKS:
        file=leaf/(label+".json")
        if not file.is_file():
            continue
        item=read(file)
        clock=item["clock"]
        result=item.get("result",{})
        facts={"wall_ns":clock["received_ns"]-clock["start_ns"],"tx_bytes":clock["tx_bytes"],
               "rx_bytes":clock["rx_bytes"],"original":pin(file),"status":result.get("status")}
        if result.get("work"):
            facts["rendering"]=result["work"]
        if result.get("last_stroke"):
            facts["native_packaging_ns"]=result["last_stroke"]["packaging_and_restore_wall_ns"]
        if label=="PRODUCT_VERIFY_REOPEN":
            facts["independent_product_wall_ns"]=result["elapsed_ns"]
        calls[label]=facts
    return calls


def one_case(name,engine,visual_folder):
    leaf=engine/name
    result=read(leaf/"RESULT.json")
    need(result["status"]=="saved_verified" and result["gui_close"]["status"]=="pass",
         "No actually saved, independently reopened ordinary endpoint")
    proof_path=leaf/"PRODUCT_REOPEN.json"
    proof=read(proof_path)
    saved=proof["save_receipt"]
    cold=proof["verification"]["readback"]
    files=proof["saved_file"]
    grade=read(visual_folder/"RESULT.json")
    expect=run.row(name)["expected"]
    expected={"1/0":expect["accepted_preview"]["evaluated_geometry_sha256"],
              "1/1":expect["final_digests"]["evaluated_geometry_sha256"],
              "0/0":expect["final_digests"]["base_geometry_sha256_from_zero_weight"],
              "restored_1/1":expect["final_digests"]["evaluated_geometry_sha256"]}
    need(proof["verified"] and cold["last_stroke"]["geometry_by_weight"]==expected and
         saved["saved_sha256"]==files["sha256"] and grade["status"]=="verified" and
         grade["file_and_published_png_unchanged"],"Cold three-state geometry, images or source custody differs")
    needle=grade["same_native_sampling"]
    need(needle["marker_motion_px"]>=read(run.INPUTS)["minimum_projected_local_motion_px"],
         "The required actual source mark is under the frozen scale")
    verdict=ROOT/"scoring"/name
    verdict.mkdir(exist_ok=False)
    visual={"independent_geometry_readback":True,"sampling_gate":"pass","native_and_images":pin(visual_folder/"RESULT.json")}
    put(verdict/"VISUAL_GATE.json",visual)
    source=read(leaf/"STAGE.json")
    row={"case":name,"status":"pass","candidate":run.product_pin("B"),
         "reopen":pin(proof_path),"visual":pin(verdict/"VISUAL_GATE.json"),
         "native_view_reopen":pin(visual_folder/"RESULT.json"),"delivery":result["delivery"],
         "geometry_by_weight":expected,"artifact_layers":saved["last_stroke"],"engine":pin(leaf/"RESULT.json"),
         "ordinary_full_wall_ns":result["wall_ns"],"timings":timings(leaf),
         "views":{name:{item:body["file"] for item,body in packet["images"].items()}
                  for name,packet in source["views"].items()}}
    put(verdict/"GRADE.json",row)
    return row


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ordinary",type=Path)
    cli.add_argument("--view",metavar="CASE=PRIVATE_DIR",action="append",default=[])
    spec=cli.parse_args()
    run.select("B")
    results={}
    for item in spec.view:
        name,sep,path=item.partition("=")
        need(sep and name in run.CASES and name not in results and path,"Invalid or duplicate case result")
        results[name]=one_case(name,spec.ordinary,Path(path))
    put(ROOT/"ENGINEERING_RESULT.json",{"products":{k:run.product_pin(k) for k in ("A","B")},
        "intake":pin(run.INPUTS),"ordinary":pin(spec.ordinary/"RESULT.json"),
        "initial_ordinary_attempts":pin(ROOT/"engineering/candidate_001/RESULT.json"),
        "transport_negative_controls":pin(ROOT/"publication_controls_001/WIRE_TERMINALS.json"),
        "cases":results,
        "controls":{case:pin(spec.ordinary/case/"RESULT.json") for case in
                    ("face_external","face_revert","face_legacy")
                    if (spec.ordinary/case/"RESULT.json").is_file()}})
