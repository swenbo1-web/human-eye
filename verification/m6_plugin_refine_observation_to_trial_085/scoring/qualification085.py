"""Verify ordinary App cross-turn exact observed selection, photos, and saved geometry."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from pathlib import Path

from replay084_085 import ROOT,image_digest
from native085 import resolved_preparation
from qualification084 import exchanges
from section084 import pin,read,save,wire


KEYS=("real_q1_refusal","preparation","preview","decision_view","review","actual_save","ordinary_verification")


def ordinary_qualification(leaf):
    result=read(leaf/"RESULT.json")
    chain=result["actual_operator_chain"]
    typical={key:read(wire.checked(chain[key])) for key in KEYS}
    prefix={f"first_scene_operation_{j}":read(wire.checked(ref)) for j,ref in enumerate(chain["actual_prefix"],1)}
    photos=typical["decision_view"]
    prepared=typical["preparation"]
    false_start=typical["real_q1_refusal"]
    rejected=true_phase(false_start,prepared)
    gallery=[row for row in prefix.values() if row["request"].get("op")=="compare_reference"]
    if len(gallery)!=2 or false_start["request"]!=prepared["request"] or false_start["received_ns"]<=gallery[1]["received_ns"]:
        raise ValueError("Qualification doesn't demonstrate both observations followed by the same action across phases")
    selected=prepared["body"]["selection"]
    provenance=resolved_preparation(gallery,prepared["request"],selected)
    if provenance["kind"]=="selected_observation_credential" and any(match["source"] is not gallery[0] for match in provenance["original_matches"]):
        raise ValueError("The App credential did not explicitly go back to the earlier observation")
    if not (result["count_actual_turns"]==0 and result["status"]=="client_preflight_pass" and selected["target"]["triangle"]==73271 and
            prepared["body"]["writes"]==prepared["body"]["moved_vertex_count"]==0 and prepared["body"]["trial_attempts_remaining"]==1):
        raise ValueError("The ordinary App preparation did not provide the correct read-only 73271 selection")
    stage=typical["preview"]["body"]
    review=typical["review"]["body"]
    commit=typical["actual_save"]["body"]
    verified=typical["ordinary_verification"]["body"]
    ref=stage["preview_ref"]
    if not (stage["scope_ref"]==prepared["body"]["scope_ref"] and ref==review["preview_ref"]==commit["preview_ref"]==photos["body"]["preview_ref"] and
            review["checks"]["status"]=="pass" and verified["operation_id"]==commit["operation_id"]):
        raise ValueError("App prepared scope, visual review and actual save did not carry the same draft")
    photo_roles={}
    for role,row in chain["four_actual_app_inline_images"].items():
        part=photos["reply"]["content"][row["content_index"]]
        target_geometry=photos["body"]["base_geometry_sha256"] if row["state"]=="before" else stage["evaluated_geometry_sha256"]
        digest=image_digest(part["data"])
        if not (part["type"]=="image" and part["mimeType"]=="image/png" and row["sha256"]==digest and row["preview_ref"]==ref and
                row["evaluated_geometry_sha256"]==target_geometry and len(b64decode(part["data"],validate=True))==row["bytes"]):
            raise ValueError("One true App image was not the expected native draft or dimensions")
        photo_roles[role]={"sha256":digest,"content_index":row["content_index"],"visual_source":row["evaluated_geometry_sha256"]}
    cold=chain["independent_actual_reopen"]
    readback=read(wire.checked(cold["verification"]))
    if not (readback["pid"]==cold["new_blender_pid"] and readback["pid"]!=cold["live_pid"] and all(readback["checks"].values()) and
            readback["restored_geometry_sha256"]==readback["evaluated_geometry_sha256"]==stage["evaluated_geometry_sha256"] and
            verified["verified"] and verified["saved_file_unchanged"] and not verified["verification_cache_hit"]):
        raise ValueError("Actual prepared file did not get a genuinely separate Blender restoration/reopen")
    args={**prefix,**typical}
    joins=exchanges(leaf,args)
    if chain["total_actual_scene_requests"]!={"ordinary_scene_business":12,"actual_nested_m4_business":6,"combined":18}:
        raise ValueError("Unexpected ordinary App setup and workflow budget")
    return {"result":pin(leaf/"RESULT.json"),"true_app_wire_rx":pin(leaf/"app_protocol/RX.jsonl"),"actual_app_request_reply_joins":joins,
            "first_ordinary_region_reselected":provenance,"first_read_only_phase_same_exact_action_refused":rejected,
            "photo_roles":photo_roles,"native_geometry":stage["evaluated_geometry_sha256"],"actual_cold_file":pin(wire.checked(cold["saved"])),
            "operator_not_model":True,"actual_business":chain["total_actual_scene_requests"]}


def true_phase(false_start,prepared):
    if not (false_start["reply"]["isError"] and false_start["phase"]==1 and false_start["before"]==false_start["after"] and
            prepared["phase"]==2 and not prepared["reply"]["isError"] and prepared["thread"]==false_start["thread"]):
        raise ValueError("Same ordinary request before and after actual user scope differs from expected phase policy")
    return True


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--slots",nargs="+",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    if any(not path.resolve(strict=True).is_relative_to(ROOT.resolve()) for path in (*args.slots,args.out.parent)):
        raise ValueError("Only actual 085 tests from the 085 evidence root may be audited")
    results=[ordinary_qualification(slot) for slot in args.slots]
    if any(result["native_geometry"]!=results[0]["native_geometry"] or result["photo_roles"]!=results[0]["photo_roles"] for result in results[1:]):
        raise ValueError("Operator reached different 73271 geometry or pictures in the fixed App slots")
    save(args.out,{"independent_actual_app_qualification":results,"same_native_result_by_arm":len(results)>1})
