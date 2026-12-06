"""Check actual ordinary review photos, choice, and reversible native shape evidence."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

import numpy as np

from replay085_086 import ROOT,four_roles
from native085 import actual_trial,verify_cold,verify_reverted
from ordinary084 import observed_sections,raw_engineering_calls,two_post_trial_bases
from score078 import draft_score
from section084 import PairedSection,pin,read,save,wire
from trial_equivalence084 import one
from view_payloads084 import actual_review_files,measure_png_difference


def true_view(leaf):
    call=one(raw_engineering_calls(leaf),"view_preview","preview_view")
    path=leaf/"stdio/RX.jsonl"
    receipts=[packet for _,packet,raw in wire.lines(path) if packet.get("id")==call["rpc_id"] and sha256(raw).hexdigest()==call["wire"]["rx_sha256"]]
    packet,=receipts
    out=four_roles(call["body"],packet["result"]["content"],call["request"])
    if len(out["all_kept_png_digests_in_real_wire_order"])!=8 or len(set(out["all_kept_png_digests_in_real_wire_order"]))!=6:
        raise ValueError("Ordinary eight-photo transport no longer matches the unchanged format")
    return {"actual_view":call,"wire_sha":pin(path),**out}


def baseline(leaf):
    slot=leaf.resolve(strict=True)
    call=true_view(slot)
    if call["required_missing_roles"]!=["portrait_before"]:
        raise ValueError("The old A did not actually reproduce the user-link gap")
    proof=actual_trial(slot)
    if proof["actual_arm"]!="A" or proof["actual_source_face"]!=73271:
        raise ValueError("A verified another physical trial")
    return {"ordinary_case":proof,"actual_eight_photo_response":call}


def independent_equal_geometry(left,right):
    with np.load(wire.checked(left["native_trial_pair"]),allow_pickle=False) as a,np.load(wire.checked(right["native_trial_pair"]),allow_pickle=False) as b:
        pair={key:bool(np.array_equal(a[key],b[key])) for key in ("world_mm","zero_mm","faces")}
        extent=float(np.linalg.norm(a["world_mm"]-b["world_mm"],axis=1).max())
    return {"arrays_equal_exactly":pair,"max_geometry_deviation_mm":extent}


def combined(leaf,decision):
    leaf=leaf.resolve(strict=True)
    calls=raw_engineering_calls(leaf)
    view=true_view(leaf)
    caption=view["actual_view"]["body"]["reviewed_draft"]
    if view["required_missing_roles"] or caption["required_roles"]!=list(view["four_roles"]):
        raise ValueError("The new ordinary B failed to publish every original required for a decision")
    name="retain_and_verify" if decision=="retain" else "revert_and_verify"
    request=caption["choices"][name]["arguments"]
    exact=[row for row in calls if row["op"]=="decide_preview" and row["request"]==request and not row["error"] and
           row["body"].get("decision_stages",{}).get("native_host_requests")==1]
    chosen,=exact
    body=chosen["body"]
    trial=one(calls,"preview","previewed")
    prepared=one(calls,"prepare_reference_trial","prepared")
    if not (body["preview_ref"]==caption["preview_ref"]==trial["body"]["preview_ref"] and prepared["body"]["scope_ref"]==trial["body"]["scope_ref"] and
            caption["operation_id"]==body["operation_id"] and body["originals"]==caption["pictures"] and
            prepared["body"]["selection"]["target"]["triangle"]==73271 and trial["rpc_id"]<view["actual_view"]["rpc_id"]<chosen["rpc_id"]):
        raise ValueError("One explicit decision failed to bind the previously approved, actually seen and unchanged native point")
    pair=leaf/"ACTUAL_NATIVE_PAIR.npz"
    if decision=="retain":
        if not (body["status"]=="verified" and body["verified"] and body["saved"] and body["save_receipt"]["preview_ref"]==body["preview_ref"] and
                body["review"]["checks"]["contact_and_face_orientation"]["status"]=="pass" and body["decision_stages"]["save_copy"]["reused"] is False):
            raise ValueError("Retain did not finish independent ordinary verification of one freshly saved approved copy")
        native=verify_cold(leaf,{**chosen,"body":body["save_receipt"]},pair)
    elif decision=="revert":
        if body["status"]!="reverted" or not body["current_state"]["exact"] or body["current_state"]["trial_attempts_used"]!=1:
            raise ValueError("Revert has not proved an exact current state with the original attempt still consumed")
        native=verify_reverted(leaf)
    else:
        raise ValueError("No ordinary decision selected")
    scorer=PairedSection()
    section=observed_sections({"feature":"horizontal_relief",**prepared["body"]["selection"]},scorer)["independent_original_sections"]
    with np.load(pair,allow_pickle=False) as after:
        effect=two_post_trial_bases(scorer,section,after["world_mm"],after["faces"])
    stations=effect["material_coordinate_readback"]["station_native_readback"]
    center,=[row for row in stations if row["step_in_front_raster_mm"]==[0.,0.]]
    declared=caption["measured_effect"]
    history=declared["historic_point_remaining"]
    independent_residuals={"center_motion_mm":center["native_actual_stroke_mm"]-declared["center_outward_motion_mm"],
                           "center_distance_before_mm":center["initial_historical_minus_current_mm"]-history["before_mm"],
                           "historic_point_remaining_mm":center["remaining_historical_minus_trial_mm"]-history["remaining_mm"]}
    if not (center["triangle"]==declared["native_triangle"]==history["native_triangle"] and history["status"]=="measured" and
            max(map(abs,independent_residuals.values()))<=.021 and declared["absolute_healthy_depth"]=="unknown_without_verified_target_curve"):
        raise ValueError("The ordinary center/remaining measurement does not agree with the independently reopened same material site")
    images=actual_review_files(leaf,leaf/"delivery/open_same_draft_review_originals")
    return {"actual_selected_relation":prepared["body"]["selection"],"explicit_decision":chosen,"actual_view":view,
            "original_review_PNGs":images,"raw_photo_differences":measure_png_difference(images),
            "native_trial_pair":pin(pair),"fixed_region_and_protection":draft_score(pair),"actual_same_material_effect":effect,
            "reviewed_draft_returned_vs_independent_center_residuals_mm":independent_residuals,
            "independent_native_result":native,"terminal":pin(leaf/"RESULT.json")}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--baseline",type=Path,nargs="+",required=True)
    cli.add_argument("--retain",type=Path)
    cli.add_argument("--revert",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    if any(not folder.resolve(strict=True).is_relative_to(ROOT.resolve()) for folder in (*args.baseline,args.retain,args.revert,args.out.parent) if folder is not None):
        raise ValueError("Only 086 evidence can receive result or photo materialization")
    proofs=[baseline(folder) for folder in args.baseline]
    pair=independent_equal_geometry(proofs[0]["ordinary_case"],proofs[1]["ordinary_case"]) if len(proofs)==2 else None
    b={option:combined(leaf,option) for option,leaf in (("retain",args.retain),("revert",args.revert)) if leaf is not None}
    comparable={option:independent_equal_geometry(proofs[0]["ordinary_case"],row) for option,row in b.items()}
    for option,row in b.items():
        expected=proofs[0]["actual_eight_photo_response"]["all_kept_png_digests_in_real_wire_order"]
        comparable[option]["same_actual_eight_picture_order_and_bytes"]=expected==row["actual_view"]["all_kept_png_digests_in_real_wire_order"]
    save(args.out,{"actual_A_ordinary_regression":proofs,"same_geometry_A_save_revert":pair,"actual_B_combined":b,"matched_A_B_existing_geometry":comparable})
