"""Recheck the 128 real midpoint calls and protected scope refusals."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from statistics import median

from rays090 import ROOT, assert_that, checked, pin, read, save
from score_holdout089 import MaterialOracle, raw_engineering_calls, run
from trial090 import measured_gui_state


CANDIDATE = "45a3a8bd1fc725d0ea8596d63a901b40e913ba63"
PREVIOUS = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089")


def actual_128(slot):
    genuine = run(MaterialOracle(),slot,CANDIDATE)
    old = read(PREVIOUS/"engineering/h01/B_holdout/ACTUAL_128_MIDPOINT_CALLS.json")
    prior = {(family,ordinal):read(checked(row["receipt"])) for family,reports in old.items() for ordinal,row in enumerate(reports)}
    new = {row["tag"]:row for row in raw_engineering_calls(slot)}
    matches=Counter()
    unknown_against_provided_pixel=Counter()
    elapsed=[]
    for (family,ordinal),before in prior.items():
        case = new[f"HOLDOUT_{family.upper()}_{ordinal:02}"]
        expected = before["value"]["material_correspondence"]
        measurement = case["body"]["material_correspondence"]
        assert_that(case["request"]==before["request"] and all(expected[key]==measurement[key] for key in
            ("status","current","historical","signed_outward_mm","tangential_mm","distance_mm",
             "current_minus_historical_world_mm","native_endpoint_error_mm","selected_reference_is_match")) and
            not case["body"].get("geometry_edit_authorized") and not case["body"].get("writes"),
            "A frozen real comparison changed material correspondence, precision, request or write authority")
        if not measurement["selected_reference_is_match"]:
            assert_that(case["body"]["transfer"]!="supported" and "prepare_with_confirmed_strength" not in case["body"].get("next_actions",{}),
                        "The unrelated same-pixel reference acquired write authority")
            unknown_against_provided_pixel[family]+=1
        matches[family]+=1
        elapsed.append(case["packet_received_ns"])
    assert_that(len(elapsed)==128 and genuine["material_coverage_gate"],"The prior 128 real midpoint comparisons lost coverage or truth")
    return {**genuine,"original_return_equal":matches,"wrong_selected_same_pixel_correctly_denied":unknown_against_provided_pixel,
            "actual_plain_median_roundtrip_ns":median(elapsed),"actual_summed_roundtrip_ns":sum(elapsed)}


def invalid_scopes(slot):
    calls={row["tag"]:row for row in raw_engineering_calls(slot)}
    old_file=PREVIOUS/"engineering/r01/B_retessellated/AUTHENTIC_REGISTERED_POINT_PREPARATION.json"
    before=read(old_file)
    observed=calls["EXACT_ARCHIVAL_73270_MEDIUM_PREPARATION"]
    assert_that(observed["request"]==before["request"] and before["value"]["reason"]=="native_continuous_fold_cap_unverified" and
                before["value"]["selection"]["target"]["triangle"]==73270 and
                not observed["body"]["writes"] and not observed["body"]["moved_vertex_count"] and
                not any(row["op"] in {"preview","decide_preview","commit","revert"} for row in calls.values()) and
                measured_gui_state(slot/"SOURCE_BEFORE.json")==measured_gui_state(slot/"SOURCE_AFTER.json"),
                "Sharper 73270 should remain an independently read preparation without new trial or unrelated motion")
    guard_names=("REAL_PROTECTED_POINT_CANNOT_PREPARE","REAL_MISMATCHED_SESSION_CANNOT_PREPARE","ACTUAL_CHANGED_GEOMETRY_EXPIRES_ORIGINAL")
    reasons={}
    for name in guard_names:
        call=calls[name]
        val=call["body"]
        assert_that((call["error"] or val.get("status")=="rejected") and not val.get("writes") and
                    not val.get("host_mutation_started",False),"Invalid source was accepted or touched the native trial")
        reasons[name]={"why":val.get("reason") or val.get("error"),"real_reply":call["detailed_receipt"],"real_wire":call["wire"]}
    return {"old_exact_73270_trial_refusal":pin(old_file),"new_same_parameters_73270":{"status":observed["body"]["status"],
             "reason":observed["body"].get("reason"),"ordinary_preparation_only":observed["detailed_receipt"],
             "geometry_moves":0,"preview_calls":0},"scope_guards":reasons,"final_native_exact":True,"terminal":pin(slot/"RESULT.json")}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--midpoints",type=Path,default=ROOT/"engineering/h01/B_holdout")
    cli.add_argument("--guard",type=Path,default=ROOT/"engineering/g01/B_dev")
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    save(args.out,{"ordinary_legacy_128_native_regression":actual_128(args.midpoints),
                   "ordinary_scopes_and_true_73270_branch":invalid_scopes(args.guard)})
    print(json.dumps(pin(args.out)))
