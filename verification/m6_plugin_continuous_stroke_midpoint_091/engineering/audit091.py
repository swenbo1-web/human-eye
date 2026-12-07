"""Qualify only real stdio attempts and coordinates from the closed engineering lanes."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from run091 import A, A_PRODUCT, ROOT, PAST, SOURCES, ensure, exact, fixed, pin, read

B="aaa07d3dc734b15d62c7b54e36535ebbd838224f"
FILES={
    "A_second":"a02/A_second","B_main":"b01/B_main","B_second":"b01/B_second",
    **{name:f"b02/B_{name}" for name in (
        "fallback","clear_control","current_front","current_behind",
        "historical_shell_front","historical_shell_behind","historical_shell_tie")},
    "plane":"b03/B_plane","wind":"b03/B_wind","stale":"b03/B_clear_control",
}


def leaf(name):
    return ROOT/"engineering"/FILES[name]


def receipt(case,tag,optional=False):
    path=leaf(case)/(tag+".json")
    return pin(path) if path.is_file() else (None if optional else pin(path))


def ordinary(case,tag):
    return read(exact(receipt(case,tag)))["value"]


def array(case,tag="ACTUAL_NATIVE_PREVIEW"):
    return np.load(leaf(case)/(tag+".npz"),allow_pickle=False)


def restored(case):
    result=read(exact(receipt(case,"RESULT")))
    trial=result["trial"]
    ensure(trial["exact_original_restored"] and trial["revert"]["current_state"]["trial_attempts_used"]==1,trial)
    with array(case,"ACTUAL_NATIVE_BEFORE") as source, array(case,"ACTUAL_NATIVE_RESTORED") as restored:
        ensure(all(np.array_equal(source[name],restored[name]) for name in ("faces","world_mm")),case)


def preview(case):
    return ordinary(case,"ORDINARY_MEDIUM_PREVIEW")


def check_fold(case,chosen=None,midpoint_attempt=None):
    stroke=preview(case)["surface_estimate"]["continuous_stroke"]
    attempts=stroke["attempts"]
    if case=="A_second":
        ensure("midpoint" not in stroke and attempts[-1]["scale"]==chosen,stroke)
    else:
        ensure(stroke["selected_scale"]==chosen and stroke["actual_native_folds"]["status"]=="pass",stroke)
        if midpoint_attempt is not None:
            midpoint=stroke["midpoint"]
            ensure(attempts[-1]["scale"]==midpoint_attempt==midpoint["scale"] and
                   midpoint_attempt==(midpoint["lower_scale"]+midpoint["higher_scale"])/2 and
                   len({step["scale"] for step in attempts})==len(attempts) and
                   midpoint["used"]==(chosen==midpoint_attempt),stroke)
    return stroke


def compare_preview(tag,other):
    with array(tag) as first, array(other) as second:
        ensure(all(np.array_equal(first[key],second[key]) for key in ("faces","world_mm")), (tag,other))


def lane(case):
    directory=leaf(case)
    result=read(exact(receipt(case,"RESULT")))
    ensure(result["status"]=="completed" and result["source_unchanged"] and
           result["closed"]["process_reaped"] and not result["closed"]["released_port"]["any_listener"], (case,result["status"]))
    expected=A if case=="A_second" else B
    ensure(read(exact(result["product"]))["product"]["commit"]==expected,case)
    conn=read(directory/"stdio/CLOSED.json")
    ensure(conn["reader_closed"] and not conn["forced"],conn)
    trial=result.get("trial",{})
    phases={}
    for key in ("DECLARED_POINT_AND_INDEPENDENT_HISTORICAL_PIXEL","GENUINE_MEDIUM_PREPARATION",
                "ORDINARY_MEDIUM_PREVIEW","SAME_DRAFT_NEUTRAL_ORIGINALS",
                "ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION","ACTUAL_RETAIN_AND_VERIFY","ACTUAL_REVERT_AND_VERIFY"):
        path=receipt(case,key,optional=True)
        if path is None:
            continue
        raw=read(exact(path))
        phases[key]={"receipt":path,"wall_ns":raw["wall_ns"],"text_utf8_bytes":raw["text_utf8_bytes"],
                     "image_count":raw["image_count"],"status":raw["value"].get("status")}
        if key=="ORDINARY_MEDIUM_PREVIEW" and raw["value"].get("status")=="previewed":
            stroke=raw["value"]["surface_estimate"]["continuous_stroke"]
            phases[key]["actual_attempt_count"]=len(stroke["attempts"])
            phases[key]["actual_attempts"]=stroke["attempts"]
            phases[key]["selected_scale"]=stroke.get("selected_scale",stroke["attempts"][-1]["scale"])
            phases[key]["whole_solver_wall_ns"]=stroke["wall_ns"]
        if key=="GENUINE_MEDIUM_PREPARATION":
            phases[key]["observed_assessment"]=raw["value"].get("assessment")
            phases[key]["native_preparation"]=raw["value"].get("preparation")
    return {"result":receipt(case,"RESULT"),"product":result["product"],"ordinary_stdio_close":pin(directory/"stdio/CLOSED.json"),
            "owned_closed":result["closed"],"wall_ns":result["wall_ns"],"ordinary_wire":{
                side:pin(directory/"stdio"/f"{side}.jsonl") for side in ("TX","RX")},
            "phases":phases,"meets_effect":trial.get("meets_effect_and_protection_gate",False),
            "whole_524":trial.get("actual_524_measurement"),"native_motion":trial.get("true_working_point_motions"),
            "images":trial.get("images"),"delivery":trial.get("delivery"),
            "fresh_blender_process":trial.get("independent_native_process"),
            "qualification":trial.get("qualification","readonly_only")}


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path, default=ROOT/"ENGINEERING_091.json")
    opts=cli.parse_args()
    results={case:lane(case) for case in FILES}
    old=PAST/"scoring/ACTUAL_MODEL_FILE_INDEPENDENT_090.json"
    old_data=read(old)
    old_gain=old_data["model_direction_independent_score"]["native_axial_gain_mm"]
    main_gain=results["B_main"]["whole_524"]["axial_gain_mm"]
    second_gain=results["B_second"]["whole_524"]["axial_gain_mm"]
    second_a_gain=results["A_second"]["whole_524"]["axial_gain_mm"]
    ensure(main_gain>.021 and main_gain>old_gain and second_gain>.021 and second_gain>second_a_gain,
           "Physical area improvement gate not met")
    check_fold("A_second",.25)
    check_fold("B_main",.375,.375)
    check_fold("B_second",.375,.375)
    fallback=check_fold("fallback",.5,.75)
    ensure(not fallback["midpoint"]["used"] and fallback["attempts"][-1]["max_increase_deg"]>8.,fallback)
    frozen=PAST/"engineering/s01/B_holdout/ACTUAL_NATIVE_PREVIEW.npz"
    with np.load(frozen,allow_pickle=False) as first, array("fallback") as second:
        ensure(all(np.array_equal(first[key],second[key]) for key in ("faces","world_mm")),
               "Real 3/4 refusal did not preserve the old .5 coordinates")
    front=preview("current_front")
    ensure(front["status"]=="no_repair" and front["deformation_visibility"]["phase"]=="before_write" and
           front["wrote_shape_key"] is False and front["transiently_written"] is False,front)
    with array("current_front","ACTUAL_NATIVE_BEFORE") as a, array("current_front","REFUSED_PREVIEW_RESTORED") as b:
        ensure(all(np.array_equal(a[k],b[k]) for k in ("faces","world_mm")),front)
    for case in ("historical_shell_tie","historical_shell_front"):
        ensure(results[case]["native_motion"]["diagnostic_exact_vertex_movement_mm"]==0.,case)
        observed=ordinary(case,"GENUINE_MEDIUM_PREPARATION")["assessment"]["material_vertex_visibility"]
        ensure(observed["requested_vertices"]>observed["certified_vertices"],observed)
        restored(case)
    for case in ("current_behind","historical_shell_behind"):
        compare_preview("clear_control",case)
        restored(case)
    for case in ("A_second","fallback","clear_control"):
        restored(case)
    for case in ("wind","plane"):
        region=ordinary(case,"ORDINARY_CHANGED")
        ensure(region["repair_direction"]["status"]=="unknown" and region["writes"]==0 and
               all(region[role]["coverage"]["paired_same_material_location"]==0 for role in ("target","reference")),region)
    for tag in ("ACTUAL_CHANGED_GEOMETRY_EXPIRES_ORIGINAL","REAL_MISMATCHED_SESSION_CANNOT_PREPARE",
                "REAL_PROTECTED_POINT_CANNOT_PREPARE"):
        data=ordinary("stale",tag)
        ensure(data.get("status")!="prepared" and not data.get("host_mutation_started",False),data)
    result={"status":"ordinary_registered_pair_and_safety_passed","frozen_ordinary_sources":pin(SOURCES),
            "product_A":pin(A_PRODUCT),"product_B":pin(ROOT/"product_091_B/PRODUCT.json"),
            "preceding_failed_private_manifest":pin(ROOT/"engineering/a01/A_second/RESULT.json"),
            "historical_A_main_no_live_timing_comparison":pin(old),
            "A_main_gain_mm":old_gain,"B_main_gain_mm":main_gain,"main_net_gain_mm":main_gain-old_gain,
            "A_second_gain_mm":second_a_gain,"B_second_gain_mm":second_gain,"second_net_gain_mm":second_gain-second_a_gain,
            "fallback_exact_archive_geometry":pin(frozen),
            "original_guard_geometry":pin(PAST/"scoring/PHYSICAL_AND_ORDINARY_CONTROLS_090.json"),
            "front_rejected_before_write":receipt("current_front","ORDINARY_MEDIUM_PREVIEW"),
            "evaluation_note":"Preparation and preview clocks are separate. Full fold attempt receipts are visible in preview; "
                              "prepare exposes summarized assessment rather than the internal solver attempt array.",
            "ordinary_cases":results}
    print(fixed(opts.output,result))


if __name__=="__main__":
    main()
