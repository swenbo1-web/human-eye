"""Join actual ordinary 087 guard requests, native edit controls and exact reversion."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from native087 import measured_gui_state
from replay086_087 import ROOT
from ordinary084 import raw_engineering_calls
from section084 import pin,read,save,wire


EXPECTED={
    "NO_EXPLICIT_CHOICE":("explicit_retain_or_revert_required",0),
    "REVERT_WITH_SAVE_FIELD":("save_delivery_field_conflicts_with_revert",0),
    "WRONG_SESSION":("decision_requires_its_original_session",0),
    "WRONG_DELIVERY":("use_only_the_arguments_of_the_selected_operation",0),
    "OTHER_EXTRA_FIELD":("use_only_the_arguments_of_the_selected_operation",0),
    "NONSTRING_DECISION_REFERENCE":("exact_current_draft_and_decision_references_required",0),
    "REAL_MIXED_DRAFT_DECISION_REF":("reviewed_draft_changed_or_not_published",0),
    "REAL_MIXED_DRAFT_PREVIEW_REF":("reviewed_draft_changed_or_not_published",0),
    "REAL_MISSING_PORTRAIT_BEFORE":("required_review_originals_missing_or_changed",0),
    "ACTUAL_PINNED_INPUT_BYTES_CHANGED":("live_scene_or_reviewed_appearance_unverified",1),
    "MALFORMED_RETAIN_ON_ACTUALLY_REVERTED_DRAFT":("reviewed_draft_changed_or_not_published",0),
    "ACTUAL_NO_RECOVERY_AFTER_GEOMETRY_CHANGED":("live_scene_or_reviewed_appearance_unverified",1),
    "WIND_READONLY_WRONG_SAVE":("reviewed_decision_not_available_in_this_scope",0),
    "OLD_SAVE_TICKET_AFTER_ACTUAL_VERIFIED_WRITE":("operation_already_wrote_or_needs_reconciliation_use_existing_verification",0),
}


def checks(leaf):
    terminal=read(leaf/"RESULT.json")
    if terminal["status"]!="passed" or not terminal["source_unchanged"]:
        raise ValueError(f"Private ordinary control failed: {leaf}")
    calls={row["tag"]:row for row in raw_engineering_calls(leaf)}
    lane=terminal["lane"]
    if lane=="safety":
        tags=[name for name in EXPECTED if name not in {"ACTUAL_NO_RECOVERY_AFTER_GEOMETRY_CHANGED","WIND_READONLY_WRONG_SAVE","OLD_SAVE_TICKET_AFTER_ACTUAL_VERIFIED_WRITE"}]
    elif lane=="external":
        tags=["ACTUAL_NO_RECOVERY_AFTER_GEOMETRY_CHANGED"]
    elif lane=="wind":
        tags=["WIND_READONLY_WRONG_SAVE"]
    else:
        tags=["OLD_SAVE_TICKET_AFTER_ACTUAL_VERIFIED_WRITE"]
    checked={}
    for tag in tags:
        item=calls[tag]
        error=item["body"]
        detail=error["decision_argument_recovery"]
        if (not item["error"] or not all(error.get(key) is False for key in
            ("executed","automatic_retry","execution_authority","host_mutation_started","connector_state_write_attempted")) or
            error.get("writes")!=0 or error.get("next_actions") or detail.get("next_request") or item["image_count"] or
            detail["status"]!="unavailable" or (detail["reason"],detail["native_read_requests"])!=EXPECTED[tag]):
            raise ValueError(f"Ordinary guard exposed a capability or different result: {tag}")
        checked[tag]=item
    result={"terminal":pin(leaf/"RESULT.json"),"refusals":checked}
    if lane=="safety":
        other=read(leaf/"ACTUAL_OTHER_DRAFT.json")
        alternate=read(wire.checked(other["read_real_other_view"]))["value"]["reviewed_draft"]["choices"]["retain_and_verify"]["arguments"]
        expected=other["own_wrong_request"]
        if (alternate!=other["separate_issued_action"] or not all(alternate[field]!=expected[field] and
            calls[tag]["request"]=={**expected,field:alternate[field]} for field,tag in
            (("decision_ref","REAL_MIXED_DRAFT_DECISION_REF"),("preview_ref","REAL_MIXED_DRAFT_PREVIEW_REF")))):
            raise ValueError("Mixed credential was not actually issued to another ordinary draft")
        disk=read(leaf/"ACTUAL_OWNED_INPUT_DIGEST_CONTROL.json")
        if (disk["before"]!=disk["restored"] or disk["before"]["sha256"]==disk["changed"]["sha256"] or
            disk["changed"]["bytes"]!=disk["before"]["bytes"]+1 or pin(wire.checked(disk["restored"]))!=disk["restored"]):
            raise ValueError("Owned input did not genuinely change and return to exact original bytes")
        active=measured_gui_state(leaf/"ACTUAL_ACTIVE_DRAFT.json")
        after=measured_gui_state(leaf/"AFTER_ARGUMENT_AND_PHOTO_NEGATIVES.json")
        plain=measured_gui_state(leaf/"SOURCE_BEFORE.json")
        restored=measured_gui_state(leaf/"SOURCE_AFTER.json")
        with np.load(leaf/"ACTUAL_NATIVE_BEFORE.npz",allow_pickle=False) as before_native,np.load(leaf/"ACTUAL_NATIVE_RESTORED.npz",allow_pickle=False) as after_native:
            restored_exact=all(np.array_equal(before_native[key],after_native[key]) for key in ("world_mm","faces"))
        if active!=after or plain!=restored or not restored_exact:
            raise ValueError("Expected exact native live geometry before and after genuine rollback")
        rollback=calls["ACTUAL_REVERT_AND_VERIFY"]
        if rollback["error"] or rollback["body"]["status"]!="reverted" or rollback["rpc_id"]>=calls["MALFORMED_RETAIN_ON_ACTUALLY_REVERTED_DRAFT"]["rpc_id"]:
            raise ValueError("The valid rollback and its own obsolete ticket were not distinctly executed")
        result.update(actual_separate_other_menu=pin(leaf/"ACTUAL_OTHER_DRAFT.json"),owned_input_bytes_control=disk,
                      actual_rollback=rollback,native_meshes_after_refusal_and_full_rollback_exact=True)
    elif lane in {"external","wind"}:
        before=leaf/("ACTUAL_ACTIVE_DRAFT.json" if lane=="external" else "SOURCE_BEFORE.json")
        after=leaf/("DIRTY_DRAFT_NOT_MOVED_OR_SAVED_BY_REJECTION.json" if lane=="external" else "SOURCE_AFTER.json")
        if measured_gui_state(before)!=measured_gui_state(after):
            raise ValueError("Actual ordinary refusal touched the source geometry or draft layers")
        result["same_native_before_after"]=[pin(before),pin(after)]
        if lane=="external":
            paths=[leaf/(name+".json") for name in ("ACTUAL_EXTERNAL_MOVE_AFTER_SAME_DRAFT_VIEW","ACTUAL_OUTSIDE_MOVE_PRESERVED","RESTORE_EXACT_QA_SCENE_MOVE_WITHOUT_REUSING_STALE_DRAFT")]
            moved,preserved,_=[read(path) for path in paths]
            if moved["response"]["result"]["result"]!=preserved["response"]["result"]["result"]:
                raise ValueError("External authored change not preserved across the rejected ordinary request")
            result["actual_external_change_records"]=[pin(path) for path in paths]
    else:
        original=calls["ACTUAL_RETAIN_AND_VERIFY"]
        retry=calls["IDENTICAL_OPERATION_AFTER_LOST_REPLY"]
        if not original["rpc_id"]<retry["rpc_id"]<calls["OLD_SAVE_TICKET_AFTER_ACTUAL_VERIFIED_WRITE"]["rpc_id"] or retry["body"]["operation_id"]!=original["body"]["operation_id"]:
            raise ValueError("Obsolete ticket did not follow the actual same-operation verification")
        result["prior_same_disk_receipt"]=original["body"]["save_receipt"]
    return result


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--slots",nargs="+",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if not all(path.resolve(strict=True).is_relative_to(ROOT.resolve()) for path in (*args.slots,args.out.parent)):
        parser.error("Accept only actual engineering guard evidence inside the isolated 087 batch")
    save(args.out,{"actual_ordinary_refusal_controls":{(path.parent.name+"/"+path.name):checks(path) for path in args.slots}})
