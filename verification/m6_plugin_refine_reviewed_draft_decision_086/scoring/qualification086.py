"""Verify the actual ordinary App's already-seeded decision branches before any model slot."""
from argparse import ArgumentParser
from pathlib import Path

from replay085_086 import ROOT,four_roles
from qualification084 import exchanges
from section084 import pin,read,save,wire


def qualify(leaf):
    terminal=read(leaf/"RESULT.json")
    check=terminal["preflight"]
    hint=read(wire.checked(terminal["prepared_handoff"]))
    seeded=read(wire.checked(hint["actual_draft"]))
    actions={}
    for row in check["actual_calls"]:
        path=wire.checked(row["proof"])
        actions[path.stem]=read(path)
    view=actions["QUALIFICATION_ACTUAL_DECISION_PNGS"]
    images=four_roles(view["body"],view["reply"]["content"],view["request"])
    ref=hint["preview_ref"]
    scope=seeded["body"]["scope_ref"]
    if not (terminal["count_actual_turns"]==0 and terminal["status"]=="client_preflight_pass" and hint["setup_business"]==3 and
            ref==view["request"]["preview_ref"]==view["body"]["preview_ref"] and scope==view["body"]["scope_ref"]):
        raise ValueError("App did not really view the isolated already-active native draft before any model turns")
    thread=terminal["opened"]["thread_id"]
    rounds=exchanges(leaf,{name:{**row,"thread":thread} for name,row in {"setup_native_preview":seeded,**actions}.items()})
    mode=check["choice"]
    use=check["actual_total_after_seed"]
    if terminal["arm"]=="B":
        exact=actions["QUALIFICATION_B_ACTUAL_CHOSEN_DECISION"]
        brief=view["body"]["reviewed_draft"]
        phases=exact["body"]["decision_stages"]
        if not (images["required_missing_roles"]==[] and check["remaining_at_actual_view"]==2 and use==5 and
                exact["request"]==brief["choices"][mode+"_and_verify"]["arguments"] and exact["body"]["operation_id"]==brief["operation_id"] and
                phases["native_host_requests"]==1 and rounds["QUALIFICATION_ACTUAL_DECISION_PNGS"]["rx_line"]<rounds["QUALIFICATION_B_ACTUAL_CHOSEN_DECISION"]["rx_line"]):
            raise ValueError("Combined App choice did not use the same actual honest menu with two remaining")
        state=exact["body"]
        if mode=="retain":
            actual_cold(state,view)
        elif state["status"]!="reverted" or not state["current_state"]["exact"] or state["current_state"]["trial_attempts_used"]!=1 or terminal["native_before"]!=terminal["native_after"]:
            raise ValueError("Actual ordinary App revert did not recover the complete initial native state")
    else:
        if images["required_missing_roles"]!=["portrait_before"] or "reviewed_draft" in view["body"]:
            raise ValueError("The A view no longer isolates the original user link gap and legacy actions")
        phases={}
        if mode=="retain":
            review=actions["QUALIFICATION_A_REVIEW"]["body"]
            saved=actions["QUALIFICATION_A_SAVE"]["body"]
            cold=actions["QUALIFICATION_A_ORDINARY_COLD"]["body"]
            if use!=4 or review["review_ref"]!=saved["review_ref"] or cold["operation_id"]!=saved["operation_id"]:
                raise ValueError("A has not used separate actual review, save and verify operations")
            actual_cold(cold,view)
        elif use!=2 or actions["QUALIFICATION_A_REVERT"]["body"]["status"]!="reverted" or terminal["native_before"]!=terminal["native_after"]:
            raise ValueError("A has not executed actual legacy revert")
    return {"actual_result":pin(leaf/"RESULT.json"),"chosen_by_operator_only":mode,"slot":terminal["slot"],"arm":terminal["arm"],
            "actual_app_wire_joins":rounds,"photos":images,"native_armed_preview_geometry":view["body"]["evaluated_geometry_sha256"],
            "separately_metered_setup":hint["setup_business"],"used_post_setup":use,"explicit_remaining_before_decision":check["remaining_at_actual_view"],
            "actual_stage_costs":phases}


def actual_cold(status,view):
    native=status["verification"]
    process=native["process"]
    readback=native["readback"]
    saved=status["save_receipt"]
    pin_=pin(Path(saved["path"]))
    if not (status["verified"] and status["status"]=="verified" and not status["verification_cache_hit"] and
            saved["saved_sha256"]==pin_["sha256"] and process["pid"]==readback["pid"]!=saved["saved_host_pid"] and process["process_reaped"] and
            native["readback"]["evaluated_geometry_sha256"]==view["body"]["evaluated_geometry_sha256"] and
            all(readback["checks"].values())):
        raise ValueError("App displayed verified before true independent native readback")


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--slots",type=Path,nargs="+",required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    if any(not folder.resolve(strict=True).is_relative_to(ROOT.resolve()) for folder in (*args.slots,args.out.parent)):
        raise ValueError("Only actual private 086 App evidence may be audited")
    rows=[qualify(slot) for slot in args.slots]
    geometry={row["native_armed_preview_geometry"] for row in rows}
    originals={tuple(row["photos"]["all_kept_png_digests_in_real_wire_order"]) for row in rows}
    if len(geometry)!=1 or len(originals)!=1:
        raise ValueError("Compared App arms or decision controls used different physical 73271 drafts or photos")
    save(args.out,{"same_actual_eight_app_PNGs_and_geometry":True,"operator_qualification_no_model_cost":rows})
