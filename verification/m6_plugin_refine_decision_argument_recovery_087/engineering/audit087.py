"""Check ordinary wire, byte-identical live arrays and original saved history."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image

from prepare087 import A_COMMIT,BOOK,PAST,ROOT,SEEDS,ensure,pin,put,read
from audit079 import calls
from audit080 import received_images,same_native_arrays

B_COMMIT="569f81357e1c92fd18b3001d179c3bf8389e43af"
ENGINEERING=ROOT/"engineering"


def closure():
    slots={}
    for filename in sorted(ENGINEERING.glob("*/*/RESULT.json")):
        value=read(filename)
        close=value["closed"]
        ensure(value["source_unchanged"] and close["status"]=="pass" and close["process_reaped"] and
               not close["released_port"]["any_listener"],close)
        stdio=filename.parent/"stdio/CLOSED.json"
        slots[filename.parent.relative_to(ENGINEERING).as_posix()]={"result":pin(filename),"status":value["status"],
            "product":value["product"],"wall_ns":value["wall_ns"],"stdout_shutdown":pin(stdio) if stdio.exists() else None,
            "Blender_shutdown":close,"actual_business":calls(filename.parent),"prior_failure":value.get("error")}
    return slots


def real(leaf,commit):
    result=read(leaf/"RESULT.json")
    ensure(result["status"]=="passed" and read(result["product"]["path"])["product"]["commit"]==commit,result)
    return result["engineering"]



def qualifying_primary(leaf,commit):
    result=read(leaf/"RESULT.json")
    if result["status"]=="passed":
        return real(leaf,commit)
    ensure(commit==B_COMMIT and read(result["product"]["path"])["product"]["commit"]==commit and
           result["source_unchanged"] and result["closed"]["status"]=="pass" and
           "in denied" in result["error"] and "reviewed_draft_changed_or_not_published" in result["error"],
           result)
    # The independent native save and readback preceded a harness-only assertion
    # about which safe post-save refusal would apply. Validate the exact returned
    # rejection and all already-completed phases rather than replay the edit.
    old=read(leaf/"OLD_SAVE_TICKET_AFTER_ACTUAL_VERIFIED_WRITE.json")
    body=old["value"]
    rejected=body["decision_argument_recovery"]
    ensure(old["is_error"] and not body["executed"] and not body["host_mutation_started"] and
           body["writes"]==0 and rejected["status"]=="unavailable" and rejected["native_read_requests"]==0 and
           rejected["reason"]=="reviewed_draft_changed_or_not_published" and "next_request" not in rejected,old)
    saved=read(leaf/"ACTUAL_RETAIN_AND_VERIFY.json")["value"]
    receipt=saved["save_receipt"]
    prior=read(leaf/"IDENTICAL_OPERATION_AFTER_LOST_REPLY.json")["value"]
    opened=read(leaf/"LEGACY_VERIFY_BY_SAME_OPERATION_ID.json")["value"]
    report=read(leaf/"native_evaluation/NATIVE.json")
    ensure(saved["status"]==prior["status"]==opened["status"]=="verified" and
           saved["operation_id"]==prior["operation_id"]==opened["operation_id"] and
           report["pid"]!=opened["verification"]["process"]["pid"]!=result["closed"]["pid"] and
           len(list((leaf/"delivery").glob("*.blend")))==1 and pin(receipt["path"])["sha256"]==receipt["saved_sha256"],saved)
    return {"delivery":pin(receipt["path"]),"ordinary_replay":prior,"independent_native":report,
            "independent_native_process":pin(leaf/"native_evaluation/PROCESS.json"),
            "preserved":read(leaf/"UNMODIFIED_DRAFT_AND_ORIGINALS.json"),
            "score":read(leaf/"UNALTERED_524_FACES_SCORE.json"),
            "no_write_wrong_retain":read(leaf/"EXACT_OLD_WRONG_RETAIN.json")["value"],
            "harness_guard_assertion_reconciled_without_rerun":pin(leaf/"RESULT.json")}

def optics(leaf,known):
    data=read(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")["value"]
    receipt=received_images(leaf,"SAME_DRAFT_NEUTRAL_ORIGINALS",data["images"])
    direct={row["role"]:pin(row["path"]) for row in data["originals_delivery"]["files"]}
    for role,exact in known.items():
        png=direct[role]
        ensure(exact==png["sha256"],png)
        with Image.open(png["path"]) as f:
            f.load()
            ensure(f.format=="PNG" and f.size==(1440,1440),png)
    return {**receipt,"actual_openable":direct}


def same_saved_arrays(leaf,now,archived):
    cold=now["independent_native"]
    ensure(pin(now["delivery"]["path"])==now["delivery"] and cold["keys"]["toggle_restored_exact"],cold)
    ensure(same_native_arrays(leaf/"ACTUAL_NATIVE_PAIR.npz",archived,("world_mm","zero_mm","faces")),
           "Live 087 coordinates differ from previous independently reopened same real material target")
    with np.load(cold["native"]["path"],allow_pickle=False) as reread,np.load(leaf/"ACTUAL_NATIVE_PAIR.npz",allow_pickle=False) as actual:
        to_mm=cold["units_m"]*1000.
        ensure(np.array_equal(actual["faces"],reread["faces"]) and np.array_equal(actual["zero_mm"],reread["off_world"]*to_mm) and
               np.array_equal(actual["world_mm"],reread["world"]*to_mm),"Cold true layer differs from active draft")
    return {"ordinary_saved":now["delivery"],"independent_raw":cold["native"],"previous_saved_actual_raw":pin(archived)}


def primary(face,a,b):
    known=read(SEEDS)[face]
    old_path=PAST/known["slot"]/"independent_082_native/NATIVE.npz"
    results={"A":qualifying_primary(a,A_COMMIT),"B":qualifying_primary(b,B_COMMIT)}
    actual={"A":a,"B":b}
    for mode in ("BEFORE","PREVIEW"):
        ensure(same_native_arrays(a/f"ACTUAL_NATIVE_{mode}.npz",b/f"ACTUAL_NATIVE_{mode}.npz",
                                  ("world_mm","faces")),"A and B native effective draft differ")
    same_files={}
    pictures={}
    errors={}
    for arm,value in results.items():
        leaf=actual[arm]
        same_files[arm]=same_saved_arrays(leaf,value,old_path)
        pictures[arm]=optics(leaf,known["old_4png_hashes"])
        error=read(leaf/"EXACT_OLD_WRONG_RETAIN.json")
        ensure(error["image_count"]==0 and not error["value"]["executed"] and value["ordinary_replay"]["verification_cache_hit"] and
               value["ordinary_replay"]["decision_stages"]["native_host_requests"]==0,error)
        errors[arm]={"envelope":pin(leaf/"EXACT_OLD_WRONG_RETAIN.json"),"text_bytes":error["text_utf8_bytes"],
                     "wall_ns":error["wall_ns"],"actual_next_request":pin(leaf/"ACTUAL_RETAIN_AND_VERIFY.json")}
        score=value["score"]
        check=read(leaf/"ACTUAL_RETAIN_AND_VERIFY.json")["value"]["review"]["checks"]["contact_and_face_orientation"]
        ensure(score["original_normal_vertices_moved"]==score["unlicensed_vertices_moved"]==0 and
               score["scored_faces"]==524 and score["adjacent_edge_evidence"]["status"]=="passed" and
               check["status"]=="pass" and check["flips"]["fail_count"]==check["contacts"]["new_penetration_count"]==0,score)
    ensure(pictures["A"]["images"]==pictures["B"]["images"],"A/B wire picture sequence differs")
    listed=[next(row for row in read(leaf/"TOOLS.json") if row["name"]=="human_eye_local_refine") for leaf in (a,b)]
    schemas=[row["inputSchema"]["properties"]["delivery"] for row in listed]
    ensure(schemas[0]=={"const":"save_copy_and_reopen"} and schemas[1]["const"]==schemas[0]["const"] and
           all(word in schemas[1]["description"] for word in ("commit","decide_preview")),schemas)
    new=results["B"]["no_write_wrong_retain"]["decision_argument_recovery"]
    ensure(new["native_read_requests"]==1 and results["B"]["preserved"]["attempts_and_operation_identity"]["used"]==1 and
           not results["B"]["preserved"]["attempts_and_operation_identity"]["native_commits"],new)
    return {"A_B_native_and_original_PNGs_equal":True,"history_draft_coordinates_reproduced":True,
            "errors":errors,"extra_native_reads_for_eligible_B":1,"extra_native_read_wall_ns":new["native_read_wall_ns"],
            "extra_text_utf8_bytes":errors["B"]["text_bytes"]-errors["A"]["text_bytes"],
            "reconciled_original_harness_result":results["B"].get("harness_guard_assertion_reconciled_without_rerun"),
            "public_actual_catalogue_delivery":schemas,"geometry_score":results["B"]["score"],"user_openable_witnesses":pictures,"editable_deliveries":same_files}


def run(out,a,b,safety,external,wind):
    matching={}
    for face in ("73271","73260"):
        matching[face]=primary(face,ENGINEERING/a/f"A_{face}",ENGINEERING/b/f"B_{face}")
    cases={"safety":safety,"external":external,"wind":wind}
    all_controls={name:real(ENGINEERING/tag/("B_"+name),B_COMMIT) for name,tag in cases.items()}
    put(out,{"status":"pass","a":A_COMMIT,"b":B_COMMIT,"frozen_casebook":pin(BOOK),
             "independent_engineering_only_historic_inputs":pin(SEEDS),"slots":closure(),"both_historical_shapes":matching,
             "ordinary_control_results":all_controls})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("out",type=Path)
    cli.add_argument("--a",default="a01")
    cli.add_argument("--b",default="b02")
    cli.add_argument("--safety",default="c01")
    cli.add_argument("--external",default="c01")
    cli.add_argument("--wind",default="c01")
    opts=cli.parse_args()
    run(opts.out,opts.a,opts.b,opts.safety,opts.external,opts.wind)
