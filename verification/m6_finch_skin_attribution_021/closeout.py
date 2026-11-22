"""Seal the native archive study, measured phases, and qualification evidence."""
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from case_io import BASE,CONTRACT,CYCLE,HERE,PRIVATE,artifact,checked,fresh,read


def summaries(res, actual):
    out={}
    for pose in ("neutral","arms_up","reach_forward"):
        row=dict(underarm={},new_proper_actual_lower_bound={},frozen_new_contacts={},retained_old_contacts={})
        for label in ("original","historical","smooth"):
            region=res["conditions"][label][pose]["edge_regions"]["historical_armpit"]
            row["underarm"][label]={k:region[k] for k in ("p95_stretch_ratio","maximum_stretch_ratio",
                                                         "p05_compression_ratio","valid_frozen_edge_count")}
            if label!="original":
                domains=res["comparisons_to_original"][label][pose]["intersection_domains"].values()
                row["frozen_new_contacts"][label]=sum(r["definite_new_count"] for r in domains)
                row["retained_old_contacts"][label]=sum(r["retained_original_pair_count"] for r in domains)
                row["new_proper_actual_lower_bound"][label]=actual["results"][label][pose][
                    "confirmed_new_proper_pairs_lower_bound"]
        out[pose]=row
    return out


def measured_costs(executed, binding, plan):
    first=read(PRIVATE/"inspect/PROCESS.json")
    measures={}
    for label,lane in executed["conditions"].items():
        writer=read(checked(lane["write_process"]))
        assess=read(checked(lane["independent_process"]))
        evidence=read(checked(lane["independent_evaluation"]))
        pose_s=sum(x["evaluation_wall_s"] for x in evidence["poses"])
        render_s=sum(x["render_wall_s"] for x in evidence["images"])
        measures[label]=dict(write_process_wall_s=writer["wall_s"],
            independent_reopen_pose_render_process_wall_s=assess["wall_s"],
            pose_evaluation_and_array_export_wall_s=pose_s, render_wall_s=render_s,
            readback_verification_setup_remainder_s=assess["wall_s"]-pose_s-render_s,
            final_render_frames=len(evidence["images"]))
    process_total = first["wall_s"]+sum(row["write_process_wall_s"]+
        row["independent_reopen_pose_render_process_wall_s"] for row in measures.values())
    eval_outer=read(PRIVATE/"EVALUATION_EXECUTION.json")
    visual=read(PRIVATE/"VISUAL_REVIEW.json")
    return dict(blender_launches=7,blender_process_wall_s=process_total,frames=18,
        read_and_bind_archives_wall_s=binding["binding_wall_s"],native_archive_inspect_process_wall_s=first["wall_s"],
        freeze_domains_and_cameras_wall_s=plan["registration_wall_s"],
        freeze_then_smoothed_weights_wall_s=read(PRIVATE/"SMOOTH.json")["wall_s"],
        native_conditions_outer_wall_s=executed["outer_wall_s"],
        conditional_native_breakdown=measures,common_m4_launches=0,
        exact_score_outer_wall_s=eval_outer["wall_s"],
        native_independent_identity_verification_s=read(PRIVATE/"NATIVE_VERIFICATION.json")["wall_s"],
        actual_triangle_identity_subset_verification_s=read(PRIVATE/"ACTUAL_INTERSECTION_WITNESSES.json")["wall_s"],
        presentation_outer_wall_s=read(PRIVATE/"PRESENTATION_PROCESS.json")["wall_s"],
        evidence_figure_manual_review=visual["observation_timing"],manual_preparation_elapsed_s=None,
        known_recovery=artifact(PRIVATE/"BIND_RECOVERY.json"),
        failures_scope="First bind failed because its private output directory had not been created. No native processing or conditions then ran.",
        measurement_scope="Use outer wall for sequential compute. Inner readback, pose and render are nested; the combined remainder includes startup, actual independent read and disjoint overhead. Archive production cost was not measured in this batch. Manual preparation duration was not instrumented.")


def main():
    started=time.perf_counter()
    source=read(PRIVATE/"BINDING.json")
    for ref in source["archives"].values():
        checked(ref)
    plan=read(PRIVATE/"PLAN.json")
    executed=read(PRIVATE/"EXECUTED.json")
    eval_file=PRIVATE/"EVALUATION.json"
    actual=read(PRIVATE/"ACTUAL_INTERSECTION_WITNESSES.json")
    if not executed["science_stages_complete"] or checked(actual["pairs_unchanged_inputs"])!=eval_file:
        raise ValueError("three_complete_and_frozen_native_conditions_required")
    native=read(PRIVATE/"NATIVE_VERIFICATION.json")
    if not native["passed"] or not native["source_unchanged"]:
        raise ValueError("native_fixed_scope_requires_proven_identity")
    for label,row in executed["conditions"].items():
        verify=read(checked(row["independent_evaluation"]))
        if verify["input_blend"]!=row["saved"]:
            raise ValueError("native_evaluation_receipt_no_longer_bound")
        checked(row["saved"])
    boards=[artifact(PRIVATE/"review"/(pose+".png")) for pose in ("neutral","arms_up","reach_forward")]
    res=read(eval_file)
    results=summaries(res,actual)
    expected_cause=all(results["arms_up"]["new_proper_actual_lower_bound"][label]>0
                       and results["reach_forward"]["new_proper_actual_lower_bound"][label]>0
                       for label in ("historical","smooth"))
    if not expected_cause:
        raise ValueError("report_conclusion_requires_readout")
    costs=measured_costs(executed,source,plan)
    cost_sheet=fresh(PRIVATE/"COSTS.json",dict(cycle_id=CYCLE,**costs))
    aggregate=fresh(PRIVATE/"RESULT_SUMMARY.json",dict(cycle_id=CYCLE,results=results,
        stages=dict(native_identity="pass",pose_matrix_replay="pass",edge_metrics="measured_all_three_poses",
                    existing_contacts="retained_and_separately_counted",
                    whole_current_tessellation_contact_count="unknown_where_diagonals_changed",
                    independent_actual_confirmed_new_proper_pairs="lower_bound_measured",
                    shoulder_local_qualification="failed_for_both_weight_treatments",
                    new_solver_or_model="not_run"),
        local_changed_rows=native["result"]["smooth"]["changed_from_original"],
        historical_changed_rows=native["result"]["historical"]["changed_from_original"],
        historical_outside_local_rows=native["result"]["historical"]["outside_frozen_local_support"],
        missing_gap="Local response reduced some high edge stretches, but did not remove the winged sleeve folds, and produced exact newly crossing triangle pairs in both lifted and forward poses.",
        old_background="The historical improvement reference is bound to its archive receipt. The previously recorded 2.694 to 2.191 is separately reproduced by 021; later 357-row historical treatment is not part of 021."))
    members=[artifact(path) for path in sorted(PRIVATE.rglob("*")) if path.is_file()]
    inv=fresh(PRIVATE/"INVENTORY.json",dict(cycle_id=CYCLE,count=len(members),members=members))
    seal=fresh(PRIVATE/"SEALED.json",dict(cycle_id=CYCLE,base=BASE,contract=CONTRACT,
        status="attributed_and_not_qualified",source_binding=artifact(PRIVATE/"BINDING.json"),
        archive_lineage=artifact(PRIVATE/"ARCHIVE_LINEAGE_AUDIT.json"),plan=artifact(PRIVATE/"PLAN.json"),
        executed=artifact(PRIVATE/"EXECUTED.json"),native_verification=artifact(PRIVATE/"NATIVE_VERIFICATION.json"),
        results=aggregate,full_metrics=artifact(eval_file),actual_intersection_witness=artifact(PRIVATE/"ACTUAL_INTERSECTION_WITNESSES.json"),
        independent_visual_review=artifact(PRIVATE/"VISUAL_REVIEW.json"),costs=cost_sheet,inventory=inv,
        boards=boards,closeout_verification_wall_s=time.perf_counter()-started,
        models=0,training=0,paid_API=0,deployment=0,full_AB=0,new_solver=0))
    index=dict(cycle_id=CYCLE,base=BASE,planning_commit=CONTRACT,status="attributed_and_not_qualified",
        source_blend_sha256=source["archives"]["base"]["sha256"],native_vertices=28318,bones=88,
        original_edges=native["native_original_edge_count"],hash_of_private_seal=seal["sha256"],
        hash_of_private_inventory=inv["sha256"],Blender_launches=costs["blender_launches"],actual_frames=costs["frames"],
        local_outputs=[dict(ref,path="private/review/"+Path(ref["path"]).name) for ref in boards],
        condition_weight_support_from_original={key:value["changed_from_original"]
                                                for key,value in native["result"].items()},
        current_qualified_candidates=0,new_models=0,training=0,paid_API=0,deployment=0)
    fresh(HERE/"INDEX.json",index)
    print(dict(status=index["status"],summary=results,Blender_process_wall_s=costs["blender_process_wall_s"]))


if __name__=="__main__":
    main()
