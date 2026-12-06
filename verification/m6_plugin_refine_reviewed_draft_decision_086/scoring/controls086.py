"""Validate real ordinary denial, idempotent return and independent reopen fault in 086."""
from argparse import ArgumentParser
from pathlib import Path

from replay085_086 import ROOT
from ordinary084 import raw_engineering_calls
from section084 import pin,read,save,wire


def receipts(leaf):
    calls=raw_engineering_calls(leaf)
    if read(leaf/"RESULT.json")["status"]!="passed":
        raise ValueError("The recorded scientific lane did not pass")
    return {row["tag"]:row for row in calls}


def reject(calls,*tags):
    observed=[]
    for tag in tags:
        row=calls[tag]
        body=row["body"]
        if body["status"] not in {"error","unknown","rejected"} or body.get("writes",0)!=0 or body.get("disk_copy_published"):
            raise ValueError(f"An explicit negative test did not reject safely: {tag}")
        observed.append(row)
    return observed


def successful_retry(leaf):
    calls=receipts(leaf)
    original=calls["ACTUAL_RETAIN_AND_VERIFY"]
    replay=calls["IDENTICAL_OPERATION_AFTER_LOST_REPLY"]
    later=calls["LEGACY_VERIFY_BY_SAME_OPERATION_ID"]
    one,second,query=[row["body"] for row in (original,replay,later)]
    if not (original["request"]==replay["request"] and original["rpc_id"]<replay["rpc_id"]<later["rpc_id"] and
            one["operation_id"]==second["operation_id"]==query["operation_id"] and one["status"]==second["status"]==query["status"]=="verified" and
            not one["verification_cache_hit"] and second["verification_cache_hit"] and query["verification_cache_hit"] and
            one["save_receipt"]==second["save_receipt"]==query["save_receipt"] and
            one["decision_stages"]["native_host_requests"]==1 and second["decision_stages"]["native_host_requests"]==0 and
            one["verification"]["process"]["pid"]==second["verification"]["process"]["pid"]==query["verification"]["process"]["pid"]):
        raise ValueError("The exact original receipt was not served again without a native write or repeat cold read")
    kept=one["save_receipt"]
    saved=pin(Path(kept["path"]))
    if saved["sha256"]!=kept["saved_sha256"] or len(list((leaf/"delivery").glob("*.blend")))!=1:
        raise ValueError("The same operation wrote a second or changed file")
    return {"ordinary_first":original,"ordinary_same_id_after_ignored_reply":replay,"ordinary_independent_legacy_lookup":later,
            "actual_same_file":saved,
            "ordinary_true_same_material_direction_still_available":calls["ARTEC_SAME_MATERIAL_DIRECTION_POSITIVE"]}


def failed_reopen(leaf):
    calls=receipts(leaf)
    original=calls["ACTUAL_FAILED_INDEPENDENT_REOPEN"]
    replay=calls["FAILED_REOPEN_SAME_OPERATION_NEVER_WRITES_AGAIN"]
    failure=read(leaf/"ACTUAL_DISK_SUBSTITUTION_AFTER_OWNED_COMMIT.json")
    one,again=original["body"],replay["body"]
    preserved=wire.checked(failure["quarantined_original"])
    damaged=wire.checked(failure["substituted_truncated_file"])
    if not (original["request"]==replay["request"] and one["operation_id"]==again["operation_id"] and
            one["status"]==again["status"]=="verification_failed" and one["disk_copy_published"] and not one["verified"] and not again["verified"] and
            one["decision_stages"]["native_host_requests"]==1 and again["decision_stages"]["native_host_requests"]==0 and
            one["save_receipt"]["saved_sha256"]==pin(preserved)["sha256"] and str(damaged)==str(Path(one["save_receipt"]["path"])) and
            damaged.read_bytes()==preserved.read_bytes()[:128]):
        raise ValueError("Damaged isolated file, preserved original, and operation verdict disagree")
    events=list((leaf/"delivery/.delivery_verification").glob(one["operation_id"]+"-*/PROCESS.json"))
    child,=events
    proc=read(child)
    if not(proc["process_reaped"] and proc["exit_code"]!=0):
        raise ValueError("The ordinary reopen fault is not a real independently reaped Blender failure")
    return {"actual_failure":original,"retry_without_native_save":replay,"detached_failed_process":pin(child),
            "damaged_private_file_do_not_offer":pin(damaged),"correct_original_quarantine":pin(preserved)}


def actual_wind(leaf):
    calls=receipts(leaf)
    result=calls["WIND_REGIONAL_ORIGINALS"]
    body=result["body"]
    evidence=body["shape_evidence"]
    native=[row["section"]["covered"] for row in evidence["sections_in_source_order"]]
    comparisons=evidence["cross_draft_same_material"]
    if native!=[4,8] or comparisons.get("repair_direction") is not None or comparisons["status"]!="unknown" or body["writes"]!=0:
        raise ValueError("Wind must keep separate original curves without transporting unsupported repair direction")
    return {"ordinary_two_draft_sections":result,"attempted_wrong_write":reject(calls,"READ_ONLY_WINDFILE_NO_DECISION_ACTION")}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--retain",type=Path,required=True)
    cli.add_argument("--revert",type=Path,required=True)
    cli.add_argument("--external",type=Path)
    cli.add_argument("--failed-reopen",type=Path,required=True)
    cli.add_argument("--wind",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    for path in (args.retain,args.revert,args.external,args.failed_reopen,args.wind,args.out.parent):
        if path is None:
            continue
        if not path.resolve(strict=True).is_relative_to(ROOT.resolve()):
            raise ValueError("Use only 086 owned controls")
    reverted=receipts(args.revert)
    external_leaf=args.external or args.revert
    external={row["tag"]:row for row in raw_engineering_calls(external_leaf)}
    external_proof=reject(external,"ACTUAL_DECISION_REFUSED_WITH_EXTERNAL_CHANGE")
    for row in external_proof:
        row["owned_control_terminal"]=pin(external_leaf/"RESULT.json")
    save(args.out,{"same_identity_after_lost_reply":successful_retry(args.retain),"actual_rejected_other_current_or_old":reject(reverted,
        "NO_RETAIN_BEFORE_REQUIRED_IMAGES","NO_REVERT_BEFORE_REQUIRED_IMAGES","ACTUAL_FULL_FACE_ORIGINAL_MISSING_AFTER_VIEW",
        "DECISION_REFERENCE_CANNOT_REVERT_OTHER_DRAFT","DISCARDED_DRAFT_REFERENCE_CANNOT_BE_USED_AGAIN"),"actual_external_refusal":external_proof,
        "saved_then_independent_reopen_failed":failed_reopen(args.failed_reopen),"wind_readonly":actual_wind(args.wind)})
