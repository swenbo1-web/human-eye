"""Authenticate what a new ordinary 064 reader could receive from the old route."""
from collections import Counter
import json
from pathlib import Path
import re

from freeze064 import BASE, ROOT, pin, read, write
from audit_model063 import native_receipt, require
from audit_ordinary060 import checked, equal_native, rpc


SOURCE_SHA="369cc0751ed9b75275a08c7d76f7441d27374975a828aa5c790843c12d01b4e9"
CANDIDATE="9d4f62e0250a81d656786c0ff23fe1e20be3b521"
OPAQUE=re.compile(r"local-refine-(?:scope|preview):[0-9a-f]{32}\b")
READER_TAGS=("CONNECTION","DIRECTORY","MEASURE_CURRENT","MEASURE_CURRENT_LITERAL","MEASURE_GENERIC","REVIEW_CURRENT")


def probe(leaf,name):
    state=read(leaf/(name+".json"))
    checked(state["rx"])
    checked(state["tx"])
    text=state["response"]["result"]["result"].strip()
    require(text.startswith("QA021=") and state["response"]["status"]=="success","Native state probe did not complete")
    return json.loads(text.removeprefix("QA021="))


def baseline(lane):
    plan=read(lane/"PLAN.json")
    result=read(lane/"RESULT.json")
    leaf=checked(result["actual"]).parent
    actual=read(leaf/"RESULT.json")
    stage=read(checked(actual["stage"]))
    mode=plan["reader_state"]
    rows=rpc(leaf)
    require(plan["original_product"]["commit"]==actual["product"]["commit"]==BASE and plan["public_injected_opaque_ids"]==0
            and actual["product"]["identity"]["source_sha256"]==SOURCE_SHA and plan["model_sessions"]==result["models"]==0
            and actual["gui_close"]["status"]=="pass" and result["status"]=="pass" and not list((leaf/"delivery").glob("*.blend*")),
            "Ordinary A source/method/custody differs from the frozen baseline")
    original=native_receipt(leaf)
    baseline_array=checked(original["base"])
    trial_array=checked(original["native_active"])
    selected=trial_array if mode=="live" else baseline_array
    require(not equal_native(baseline_array,trial_array) and equal_native(selected,checked(stage["after_read_only"]))
            and equal_native(baseline_array,leaf/"NATIVE_AFTER_REVERT.npz"),"Ordinary baseline shape did not match stage or exact restoration")
    base_key,trial_key,read_key,revert_key=(probe(leaf,label) for label in ("NATIVE_ORIGINAL","ACTIVE_KEY_STATE","AFTER_READER","AFTER_REVERT"))
    require(base_key==revert_key and (trial_key if mode=="live" else revert_key)==read_key
            and len(trial_key["keys"])==2 and trial_key["keys"][1][:2]==["Human Eye · Local Lift",1.0],
            "Read-only probes did not preserve exact evaluated shape key or normal rollback")
    catalog=read(leaf/"TOOLS.json")["tools"]
    refine,=[tool for tool in catalog if tool["name"]=="human_eye_local_refine"]
    require(refine["inputSchema"]["properties"]["session_id"]["const"]=="local-refine-064" and not OPAQUE.search(json.dumps(catalog)),
            "Old real catalog leaked opaque or foreign preview state")
    old_follow=original["body"]["preview"]["next_actions"]["measure_points"]
    ids=original["body"]["scoped_current_identity"]
    require(all(old_follow["arguments"][field]==ids[field] for field in ("scope_ref","preview_ref","target_id")),
            "Actual same A operator positive control dropped the full explicit measurement")
    records={}
    for name in READER_TAGS:
        path=leaf/("READER_"+name+".json")
        recorded=read(path)
        one,=[row for row in rows if row["method"]=="tools/call" and row["request"]["name"]==recorded["tool"]
              and row["request"]["arguments"]==recorded["arguments"] and row.get("body")==recorded["body"]]
        require(recorded["is_error"]==one["is_error"] and not OPAQUE.search(json.dumps(recorded["body"]))
                and not OPAQUE.search(json.dumps(recorded["arguments"]))
                and "current_mark_readback" not in recorded["body"] and not one["image_blocks"],
                "Ordinary A returned a route or measure that could already recover the current draft")
        records[name]={"tool":recorded["tool"],"args":recorded["arguments"],"is_error":one["is_error"],
                       "reason":recorded["body"].get("error"),"status":recorded["body"].get("status"),
                       "exact_request":one["sent"],"ordinary_reply":one["received"],"clock":one["time"],"typed":pin(path)}
    require(records["DIRECTORY"]["status"]=="complete" and not records["CONNECTION"]["is_error"]
            and records["MEASURE_CURRENT"]["reason"]==records["MEASURE_CURRENT_LITERAL"]["reason"]=="local_refine_operation_arguments_invalid"
            and records["REVIEW_CURRENT"]["reason"]=="RefineRefused: local_refine_preview_reference_expired",
            "The reported A discovery break did not arise on the actual service")
    scoped=Counter(row["request"]["arguments"].get("op") for row in rows if row["method"]=="tools/call")
    require(scoped["preview"]==scoped["revert"]==1 and scoped["commit"]==0,"Extra state-changing calls in controlled old ordinary fixture")
    return {"status":"real_old_reader_no_discovery","state":mode,"old_trial_produced":pin(leaf/"OPERATOR_PREVIEW.json"),
            "old_reader_scope_from_real_catalog":refine["inputSchema"]["properties"]["session_id"]["const"],
            "actual_old_measure_action_visible_only_to_operator":old_follow,"catalog":pin(leaf/"TOOLS.json"),"actual_wire":records,
            "no_model_or_original_saved":True,"poses_unchanged_during_reads":True,"original":pin(baseline_array),"trial":pin(trial_array),
            "after_read_only_native":stage["after_read_only"],"after_revert":pin(leaf/"NATIVE_AFTER_REVERT.npz"),"actual_control":pin(leaf/"RESULT.json")}


def candidate(lane):
    original_plan=read(lane/"PLAN.json")
    result=read(lane/"RESULT.json")
    inner=checked(result["actual"])
    leaf=inner.parent
    actual=read(inner)
    stage=read(checked(actual["stage"]))
    require(original_plan["candidate"]["commit"]==actual["product"]["commit"]==CANDIDATE and result["status"]=="pass"
            and actual["gui_close"]["status"]=="pass" and result["model_sessions"]==0,
            "Candidate actual runtime or closure changed")
    variant=result["variant"]
    metered=rpc(leaf)
    tags=["READER_EXTERNAL_UNVERIFIED"] if variant=="external" else ["READER_MEASURE_CURRENT"]
    if variant in {"live","moderate"}:
        tags.extend(["OPERATOR_EXPLICIT_POINTS","READER_FOREIGN_SESSION","READER_CURRENT_WITH_SCOPE"])
    if variant=="reverted":
        tags.append("OPERATOR_OLD_DRAFT_REF")
    raw={}
    for tag in tags:
        path=leaf/(tag+".json")
        declared=read(path)
        packet,=[row for row in metered if row["method"]=="tools/call" and row["request"]["name"]==declared["tool"]
                 and row["request"]["arguments"]==declared["arguments"] and row.get("body")==declared["body"] and row["is_error"]==declared["is_error"]]
        raw[tag]={"is_error":packet["is_error"],"body":packet["body"],"request_bytes":packet["sent"],"reply_bytes":packet["received"],
                  "clock":packet["time"],"receipt":pin(path),"images":packet["image_blocks"]}
        require(not packet["image_blocks"],"Text-only current draft query generated images")
    primary=raw[tags[0]]["body"]
    stale_or_foreign=[raw[tag] for tag in tags if tag in {"READER_FOREIGN_SESSION","READER_CURRENT_WITH_SCOPE","OPERATOR_OLD_DRAFT_REF","READER_EXTERNAL_UNVERIFIED"}]
    require(all(row["is_error"] and "current_mark_readback" not in row["body"] for row in stale_or_foreign),
            "Denied actual query recovered stale or wrong-context point data")
    opaque_leak=OPAQUE.search(json.dumps(primary))
    require(not opaque_leak,"Read-only current draft exposed the actual mutable selection keys")
    if not raw[tags[0]]["is_error"]:
        cost=primary["read_cost"]
        require(primary["writes"]==0 and primary["wrote_shape_key"] is False and primary["read_only"]
                and cost["native_geometry_reads"]==1 and cost["full_scene_captures"]==cost["solver_calls"]==cost["renders"]==0,
                "Read-only current operation added unauthorized work")
    if variant in {"live","moderate"}:
        explicit=raw["OPERATOR_EXPLICIT_POINTS"]["body"]
        comparison=explicit["current_mark_readback"]
        source_pixels={p["triangle"]:p["views"]["front"]["current_full_xy"] for p in explicit["target_evidence"]["points"]}
        current=primary["current_mark_readback"]
        require(primary["status"]=="measured" and current["trial_attempts_remaining"]==comparison["trial_attempts_remaining"]==0
                and current["evaluated_geometry_sha256"]==comparison["evaluated_geometry_sha256"]
                and "prestroke_check" not in primary and "next_actions" not in primary
                and len(current["marks"])==len(comparison["marks"])==2,
                "Same-draft current result was forecast, misbound or provided mutation recipe")
        for point,previous_point in zip(current["marks"],comparison["marks"],strict=True):
            both=set(point)&set(previous_point)
            require(all(point[key]==previous_point[key] for key in both) and point["front_current_full_xy"]==source_pixels[point["triangle"]]
                    and point["visibility"]["status"]=="verified","Current and explicit mark measurements disagreed")
    if variant=="reverted":
        require(primary["status"]=="no_active_draft" and primary["current_draft_review"]["status"]=="none"
                and "current_mark_readback" not in primary and "draft_identity_sha256" not in primary["current_draft_review"],
                "Actual no-current reply claimed a measured zero draft or stale identity")
    if variant=="ambiguous":
        require(primary["status"]=="insufficient_evidence" and primary["current_draft_review"]["status"]=="active"
                and primary["current_draft_review"]["marked_read_reason"]=="current_sparse_target_not_unique"
                and "current_mark_readback" not in primary,"Unknown markings erased active state or selected a foreign target")
    holder=native_receipt(leaf)
    restored=leaf/"NATIVE_AFTER_REVERT.npz"
    require(equal_native(checked(holder["base"]),restored) and not list((leaf/"delivery").glob("*.blend*")),"Candidate published or failed to restore")
    if variant=="external":
        ext=stage["external"]
        foreign=checked(ext["foreign_geometry"])
        require(equal_native(foreign,checked(ext["after_read"])) and not equal_native(foreign,checked(holder["native_active"])),
                "External native shape was never different or was mutated by the read")
    else:
        expected=holder["base"] if variant=="reverted" else holder["native_active"]
        require(equal_native(checked(expected),checked(stage["after"])),"Ordinary candidate current-state query mutated the draft")
    return {"real_ordinary":pin(inner),"kind":variant,"packets":raw,"independent_native":holder["physically_observed_marks"],
            "native_rollback":pin(restored),"exact_post_read_preservation":True}


if __name__=="__main__":
    import argparse

    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ordinary",type=Path,default=ROOT/"ordinary")
    cli.add_argument("--B",nargs="+")
    cli.add_argument("--out",type=Path,required=True)
    opts=cli.parse_args()
    names=opts.B or ("a_live_001","a_reverted_001")
    check=candidate if opts.B else baseline
    write(opts.out,{"status":"candidate_same_draft_and_safe_controls" if opts.B else "old_baseline_gap_confirmed",
                    "native_ordinary_runs":{name:check(opts.ordinary/name) for name in names},"model_turns":0})
