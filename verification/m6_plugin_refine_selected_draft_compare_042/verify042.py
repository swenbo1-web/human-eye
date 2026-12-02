"""Verify the lawful A path, compare matched ordinary receipts and retain phase costs."""
from __future__ import annotations

import argparse
from pathlib import Path

import run042 as run

ROOT=run.ROOT
STAGES=("FIRST_READONLY_PLAN","FIRST_VISIBLE_PREVIEW","FIRST_COMPLETE_VIEW","FIRST_ORDINARY_REVIEW",
        "SECOND_READONLY_PLAN","SECOND_VISIBLE_PREVIEW","SECOND_COMPLETE_VIEW","SECOND_ORDINARY_REVIEW",
        "SECOND_REPEATED_REVIEW","SECOND_REPEATED_VIEW","REVERT_SECOND",
        "RESTORED_FIRST_ORDINARY_REVIEW","RESTORED_FIRST_COMPLETE_VIEW")


def bytes_per_case(leaf):
    result={}
    for stage in STAGES:
        path=leaf/(stage+".json")
        if path.is_file():
            receipt=run.read(path)
            result[stage]=receipt["full_reply_utf8_bytes"]
    return result


def actual_cost(leaf):
    case=run.read(leaf/"CASE.json")
    costs=run.prior.cost.work(leaf)
    media={}
    for stage in ("FIRST_COMPLETE_VIEW","SECOND_COMPLETE_VIEW","SECOND_REPEATED_VIEW","RESTORED_FIRST_COMPLETE_VIEW"):
        path=leaf/(stage+".json")
        if path.is_file():
            contents=run.read(path)["body"]
            media[stage]={"native_image_work":contents.get("work"),"png_bytes":sum(img["bytes"] for img in contents.get("images",[]))}
    return {"whole_case_wall_ns":case["wall_ns"],"body_utf8_bytes":bytes_per_case(leaf),"ordinary_transport":costs,
            "official_renders":media,"owned_exit":run.read(leaf/"OWNER_EXIT.json")}


def a_gate(leaf):
    pairs={}
    for name in run.SEQUENCE:
        case=run.read(leaf/name/"CASE.json")
        run.need(case["status"]=="two_actual_drafts" and case["matched_first_after_revert"],
                 "Baseline had no lawful ordinary same-scope replacement")
        first,second=case["first"],case["second"]
        profile=case["second_review"]["local_profile"]
        run.need(second["scope_ref"]==first["scope_ref"] and
                 second["visible_support"]["basis_preview_ref"]==first["preview_ref"],
                 "Second real write had no first draft authority link")
        run.need(profile["binding"]["before_preview_ref"] is None and
                 profile["binding"]["before_geometry_sha256"]==first["base_geometry_sha256"] and
                 "draft_comparison" not in case["second_review"],
                 "A already carried a complete explicit selected-draft comparison")
        old={k:v["sha256"] for k,v in case["first_view"]["meta"].items() if k.endswith("_before")}
        before={k:v["sha256"] for k,v in case["second_view"]["meta"].items() if k.endswith("_before")}
        run.need(old==before,"Ordinary A used different image reference geometry")
        pairs[name]={"actual_lawful_two_drafts":True,"current_shapes_exact":True,
                     "old_auto_delta_is_original_to_current":True,"explicit_selected_delta_present":False,
                     "prior_shift_ref":second["visible_support"]["basis_preview_ref"],
                     "ordinary_pictures_before_is_original":True,"revert_exact":True,
                     "body":run.pin(leaf/name/"CASE.json"),"cost":actual_cost(leaf/name)}
    return {"status":"actual_gap_found","lanes":pairs,"models":0}


def compare(gate,leaf_a,leaf_b):
    output={}
    for key in run.SEQUENCE:
        a,b=(run.read(path/key/"CASE.json") for path in (leaf_a,leaf_b))
        run.need(b["status"]=="two_actual_drafts" and b["matched_first_after_revert"],"B introduced native execution drift")
        for keypart in ("first","second"):
            run.need(a[keypart]["evaluated_geometry_sha256"]==b[keypart]["evaluated_geometry_sha256"] and
                     a[keypart]["shape_key_coordinate_sha256"]==b[keypart]["shape_key_coordinate_sha256"],
                     "B changed underlying old dose")
            run.need(run.exact_pics(a[keypart+"_view"],b[keypart+"_view"]),"B changed ordinary renderer pixels or frame")
            run.need(a[keypart+"_review"]["local_profile"]["sections"]==b[keypart+"_review"]["local_profile"]["sections"],
                     "Existing original-anchored readings changed")
        current=b["second_review"]["draft_comparison"]
        preview=b["second"]["draft_comparison"]
        live=b["second_repeated_review"] if "second_repeated_review" in b else b["repeated_review"]
        repeat=live["draft_comparison"]
        for prop in ("binding","center","sections"):
            run.need(current[prop]==preview[prop]==repeat[prop],"Same endpoint report changed under re-read")
        geometry=current["binding"]
        run.need(geometry["previous"]["preview_ref"]==b["first"]["preview_ref"] and
                 geometry["current"]["preview_ref"]==b["second"]["preview_ref"],
                 "New comparison claims a source from a different draft")
        relative=current["sections"]["horizontal_radius_div_2"]["relative_to_previous"]["center_sag_decrease_mm"]
        cumulative=current["sections"]["horizontal_radius_div_2"]["relative_to_original"]["center_sag_decrease_mm"]
        target=.25174264080166875 if key=="forward" else -.25174264080166875
        original=.457677540671891 if key=="forward" else .205934899870222
        run.need(abs(relative-target)<.008 and abs(cumulative-original)<.008,"Signed scope/anchor difference failed")
        output[key]={"same_prior_approved_shapes_and_png":True,"cached_pair_repeat_exact":True,
                     "correctly_distinguished_7mm":{"relative_previous":relative,"cumulative_original":cumulative},
                     "A":actual_cost(leaf_a/key),"B":actual_cost(leaf_b/key)}
    for key,expected in (("external","external_refused"),("occlusion","occlusion_refused")):
        states={arm:run.read(root/key/"CASE.json")["status"] for arm,root in (("A",leaf_a),("B",leaf_b))}
        run.need(all(status==expected for status in states.values()),key+" ordinary refusal changed")
        output[key]={"states":states,"A":actual_cost(leaf_a/key),"B":actual_cost(leaf_b/key)}
    return {"status":"pass","cases":output,"baseline_gate":run.pin(gate),
            "scope":"single observation of each case; cost of actual operations, no broad speed claim","models":0}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("A","compare"))
    p.add_argument("output",type=Path)
    x=p.parse_args()
    before=ROOT/"engineering"/"stock_001"
    value=(a_gate(before) if x.mode=="A" else
           compare(ROOT/"engineering/A_ACTUAL_GATE.json",before,ROOT/"engineering/candidate_001"))
    run.put(x.output,value)


if __name__=="__main__":
    main()
