"""Freeze native 090 results, keeping scope-control refusal distinct from repair success."""
from pathlib import Path

import numpy as np
from PIL import Image

from prepare090 import A_PRODUCT, BOOK, PAIRS, PROGRAM, REUSE, ROOT, ensure, exact, pin, put, read


def ordinary_slot(leaf):
    result=read(leaf/"RESULT.json")
    native=read(leaf/"native/TERMINAL_OWNERSHIP.json")
    transport=read(leaf/"stdio/CLOSED.json")
    ensure(result["status"]=="completed" and result["source_unchanged"] and native["process_reaped"] and
           native["exit_code"]==0 and not native["released_port"]["any_listener"] and
           transport["exit_code"]==0 and transport["reader_closed"] and not transport["forced"],leaf)
    return {"result":pin(leaf/"RESULT.json"),"close":pin(leaf/"native/TERMINAL_OWNERSHIP.json"),
            "ordinary_stdio_close":pin(leaf/"stdio/CLOSED.json"),"ordinary_response_wire":pin(leaf/"stdio/RX.jsonl")}


def prepare_evidence(leaf):
    path=leaf/"GENUINE_MEDIUM_PREPARATION.json"
    reply=read(path)["value"]
    evidence=reply.get("assessment",{}).get("material_vertex_visibility",reply.get("material_vertex_visibility"))
    return {"receipt":pin(path),"status":reply["status"],"reason":reply.get("reason"),
            "measured_surface_visibility":evidence,"actual_native_stages":reply["preparation"]}


def required_photos(leaf,entry):
    path=leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json"
    actual=read(path)
    photos=entry["images"]
    ensure(set(photos)=={"closeup_before","closeup_preview","portrait_before","portrait_preview"},photos)
    old={part["sha256"] for part in actual["images"]}
    for file in photos.values():
        ensure(exact(file).suffix==".png" and file["sha256"] in old,photos)
        with Image.open(file["path"]) as decoded:
            decoded.load()
            ensure(decoded.format=="PNG" and decoded.size==(1440,1440),file)
    return {"true_ordinary_actual_pictures":pin(path),"four_actual_role_originals":photos}


def actual_positive(leaf,*,saved):
    confirmed=ordinary_slot(leaf)
    trial=read(exact(confirmed["result"]))["trial"]
    ensure(trial["qualification"]=="effect_and_protection_passed" and
           trial["actual_524_measurement"]["axial_gain_exceeds_repeatability"],trial)
    record={**confirmed,**required_photos(leaf,trial),"physical_array_before":pin(leaf/"ACTUAL_NATIVE_BEFORE.npz"),
            "physical_array_preview":pin(leaf/"ACTUAL_NATIVE_PREVIEW.npz"),
            "whole_524_mesh_metrics":pin(leaf/"ACTUAL_FIXED_524_FACE_SCORE.json"),
            "ordinary_preparation":prepare_evidence(leaf),"actual_preview":pin(leaf/"ORDINARY_MEDIUM_PREVIEW.json"),
            "genuine_ordinary_contact_protection":trial["actual_ordinary_review"]}
    if saved:
        item=trial["delivery"]
        ensure(exact(item).suffix==".blend" and trial["independent_native"]["keys"]["toggle_restored_exact"] and
               trial["ordinary_followup"]["status"]=="verified",trial)
        return {**record,"actual_independently_verified_engineering_file":item,
                "actual_native_cold_readback":trial["independent_native"],
                "cold_process":trial["independent_native_process"],"no_repeat_save":trial["single_file_after_replay"],
                "ordinary_after_actual_save":pin(leaf/"ACTUAL_RETAIN_AND_VERIFY.json")}
    ensure(trial["exact_original_restored"] and trial["revert"]["current_state"]["trial_attempts_used"]==1,trial)
    return {**record,"precise_reverted_draft":pin(leaf/"ACTUAL_REVERT_AND_VERIFY.json"),
            "physical_restored_array":pin(leaf/"ACTUAL_NATIVE_RESTORED.npz")}


def seal(output,controls_run,guard_run,holdout_run):
    raw=ROOT/"engineering"
    bstock=ROOT/"product_090_final/PRODUCT.json"
    a,b=read(A_PRODUCT),read(bstock)
    ensure(a["product"]["commit"]=="4f43289e6c5f8857ce336810498f405643462ff3" and
           b["product"]["commit"]=="45a3a8bd1fc725d0ea8596d63a901b40e913ba63","Primary source changed")
    a_hold=actual_positive(raw/"a01/A_holdout",saved=False)
    before=raw/"b02"
    second={case:actual_positive(before/("B_"+case),saved=False) for case in ("dev","holdout")}
    final=raw/"s01"
    quals={case:actual_positive(final/("B_"+case),saved=True) for case in ("dev","holdout")}
    for row in quals.values():
        ensure(read(exact(row["result"]))["product"]==pin(bstock),"Saved draft came from a different product")
    with np.load(exact(a_hold["physical_array_preview"]),allow_pickle=False) as prior, \
         np.load(exact(quals["holdout"]["physical_array_preview"]),allow_pickle=False) as current:
        ensure(np.array_equal(prior["world_mm"],current["world_mm"]) and np.array_equal(prior["faces"],current["faces"]),
               "True A holdout stroke geometry changed in final B")
    controls=ROOT/"gallery/c02/PAIR_INDEX.json"
    cases=read(controls)["pairs"]
    proofs={}
    for case,src in cases.items():
        leaf=raw/controls_run/("B_"+case)
        record=ordinary_slot(leaf)
        actual=read(exact(record["result"]))["trial"]
        summary=prepare_evidence(leaf) if (leaf/"GENUINE_MEDIUM_PREPARATION.json").is_file() else None
        actual_move=actual.get("true_working_point_motions",{}).get("diagnostic_exact_vertex_movement_mm")
        if src["archive_separate_occluder_present"]:
            okay=actual["qualification"]=="preparation_refused" and actual["reason"]=="historical_full_visible_scene_unverified"
        elif src["expected_exact_vertex_blocked"]:
            # Either stop the verified real stroke or write zero to its exact blocked material corner.
            exact_layer=summary["measured_surface_visibility"] if summary else None
            held=bool(exact_layer and exact_layer["complete_sources"] and
                      36316 in exact_layer.get("held_vertices",[]) and
                      exact_layer["vertices_with_interior_witness"]==exact_layer["requested_vertices"] and
                      any(reason.startswith("exact_") for reason in exact_layer["unknown_by_reason"]))
            okay=bool(held and actual["legitimate_refusal_or_blocked_point"] and (actual_move is None or actual_move==0.))
        else:
            clean=read(exact(quals["dev"]["result"]))["trial"]["true_working_point_motions"]
            actual_full=actual.get("true_working_point_motions")
            layer=summary["measured_surface_visibility"] if summary else None
            okay=(actual_full is not None and actual_full==clean and bool(actual.get("exact_original_restored")) and
                  layer is not None and layer["certified_vertices"]==layer["requested_vertices"] and not layer["unknown_by_reason"])
            if okay:
                with np.load(leaf/"ACTUAL_NATIVE_PREVIEW.npz",allow_pickle=False) as tested, \
                     np.load(exact(quals["dev"]["physical_array_preview"]),allow_pickle=False) as clear:
                    okay=bool(np.array_equal(tested["world_mm"],clear["world_mm"]) and
                              np.array_equal(tested["faces"],clear["faces"]))
        proofs[case]={**record,"registered_gallery":src["gallery"],"proved_placement":src["actual_full_fixture_truth"],
                      "ordinary_preparation_and_exact_target_evidence":summary,
                      "exact_vertex_moved_mm_if_trial_written":actual_move,"scope_control_passed":bool(okay)}
    guard=raw/guard_run/"B_dev"
    replay=raw/holdout_run/"B_holdout"
    previous_unknown={}
    for case in ("dev","holdout"):
        initial=raw/"b01"/("B_"+case)
        failure=prepare_evidence(initial)
        ensure(failure["status"]=="rejected" and failure["reason"]=="historical_full_visible_scene_unverified",failure)
        previous_unknown[case]={**ordinary_slot(initial),"old_literal_safe_refusal":failure}
    checks=read(guard/"RESULT.json")["trial"]
    expected={"qualification":"previous_128_ordinary_material_points_preserved"}
    ensure(read(replay/"RESULT.json")["trial"]["qualification"]==expected["qualification"],replay)
    repeat=read(replay/"ACTUAL_128_MIDPOINT_CALLS.json")
    stats={label:{"total":len(rows),"same_material_and_measurement":sum(row["identical_089_geometry_evidence"] for row in rows),
              "explicit_same_pixel_mismatch":sum(not row["historical_same_pixel_was_true_material_match"] for row in rows)}
              for label,rows in repeat.items()}
    gate=all(row["scope_control_passed"] for row in proofs.values())
    put(output,{"cycle_id":ROOT.name,"status":"passed" if gate else "partial",
        "native_engineering_acceptance":"pass" if gate else "scope_control_failed","natural_eligible":bool(gate),
        "phase":"native_only_requires_separate_actual_App_and_independent_cold_rerender",
        "candidate_commit":b["product"]["commit"],
        "production_or_models_not_counted_in_native":True,"products":{"baseline":pin(A_PRODUCT),"candidate":pin(bstock)},
        "fixed_scope":pin(BOOK),"same_material_73260_source_freeze_and_independent_target_gate":pin(PROGRAM),
        "real_previous_A_development":pin(REUSE),"actual_A_holdout_medium_revert":a_hold,
        "isolated_same_draft_corrected_B2_revert":second,"final_B_actual_save_and_independent_reopen":quals,
        "A_and_B_holdout_exact_active_geometry_equal":True,
        "real_registered_foreground_and_tied_layer_controls":proofs,"real_private_control_fixture_index":pin(controls),
        "actual_scope_expiry_and_sharp_73270":{**ordinary_slot(guard),"checks":checks},
        "previous_128_ordinary_holdout_actual_regression":{**ordinary_slot(replay),"facts":stats,
            "actual_receipts":pin(replay/"ACTUAL_128_MIDPOINT_CALLS.json")},
        "initial_clean_scene_runtime_refusals_preserved":previous_unknown,
        "first_private_builder_import_failure_retained":pin(ROOT/"gallery/c01/private_inputs/CLOSED.json")})
    print(pin(output))


if __name__=="__main__":
    from argparse import ArgumentParser
    p=ArgumentParser(description=__doc__)
    p.add_argument("--controls",default="c01")
    p.add_argument("--guard",default="g01")
    p.add_argument("--replay",default="h01")
    p.add_argument("--out",type=Path,default=ROOT/"ENGINEERING_FINAL.json")
    o=p.parse_args()
    seal(o.out,o.controls,o.guard,o.replay)
