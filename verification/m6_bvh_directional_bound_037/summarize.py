"""Summarize completed 037 stage-one receipts without running any geometry."""
from collections import Counter
import json

from driver import HERE, RAW, pin, read


def artifact(path):
    return pin(RAW/path)


def scene(name):
    folder=RAW/"offline"/name/"initial"
    result=read(folder/"RESULT.json")
    a=read(folder/"A.json")
    shadow=read(folder/"SHADOW_RAW.json")
    assert a["checkpoints"]==shadow["checkpoints"]
    assert result["status"]=="shadow_equal_original"
    assert result["probe_counts"].get("new_root_exclusions",0)==0
    assert not result["perturbation_pass"] and not result["worth_prototype_on_this_scene"]
    totals=Counter()
    for row in a["rows"]:
        totals.update({k:n for k,n in row["result"]["work"].items() if type(n) is int})
    paired={"raw":[pin(folder/f) for f in ("FROZEN.json","A.json","SHADOW_RAW.json","BASELINE_TRUTH.json","RESULT.json")],
            "offline_arms":{"A_ns":result["A_ns"],"shadow_ns":result["shadow_ns"],
                            "delta_ns":result["delta_ns"],"perturbation_pass":result["perturbation_pass"],
                            "per_pair_boundary_clocks_with_shared_checkpoint_overhead":True,
                            "applied_cap_ns":min(30_000_000,result["A_ns"]*.05)},
            "theorem_scope":"exact child boxes, current frame and already-proved incumbent",
            "ordinary_bvh_pairs":len(a["rows"]),"A_totals":dict(totals),"checkpoint_equality":a["checkpoints"],
            "probe_counts":result["probe_counts"],"bounded_additional_exclusions":0,
            "old_trajectory_new_descendant_domains":0,"removable_baseline_ns":0,
            "direct_narrow_calls_saved":0,"proof_checks_ns":result["proof_cost_ns"],
            "diagnostic_arithmetic_net_ns":result["liberal_observed_net_ns"],
            "net_policy":"diagnostic measured check/projection slice only; perturbation exceeded cap and no release net speed is inferred",
            "exact_truth":pin(folder/"BASELINE_TRUTH.json"),"worth_prototype":False}
    if name=="D48":
        data=read(folder/"032_COMPARISON.json")
        assert data["matches"]==47 and not data["mismatches"]
        paired["actual_036_count_equivalence"]=pin(folder/"032_COMPARISON.json")
    return paired


def main():
    native_path=RAW/"native/RESULT.json"
    native=read(native_path)
    assert native["status"]=="pass" and native["Blender_processes"]==7
    assert native["all_exit_zero_and_owned_processes_reaped"] and native["original_assets_unchanged"]
    assert not native["performance_trials"] and not native["product_requests"]
    truth_names=("d48_actual_cold","d48_actual_edited","assembly_rotated_cold","assembly_rotated_edited")
    frozen_truth={}
    for name in truth_names:
        rel=f"oracle/{name}/RESULT.json"
        row=read(RAW/rel)
        assert row["status"]=="pass"
        proof=row.get("winner_fraction_oracle",row.get("oracle"))
        frozen_truth[name]={"receipt":artifact(rel),"wall_s":row["wall_s"],"cpu_s":row["CPU_s"],
             "canonical_native_rows":proof["canonical_native_triangle_rows"],
             "distance_m":proof["correctly_rounded_distance_m"],
             "distance_squared_m_exact":proof["distance_squared"],
             "total_independent_primitive_pairs":proof["full_pair_count"]}
        if name.startswith("d48"):
            assert row["candidate_count"]==47
            frozen_truth[name]["D48_independent_candidate_certificates"]=47
    input_index={"baseline":artifact("identity/INSTALL.json"),"native":artifact("native/INPUTS.json"),
                 "native_lifecycle":pin(native_path),"native_post_window":artifact("native/POST_WINDOW.json"),
                 "D48_edit_selection":artifact("native/D48_EDIT_SELECTION.json"),"independent_truth":frozen_truth,
                 "small_independent_geometry":artifact("oracle/controls_01/RESULT.json"),
                 "shadow_small_control":artifact("offline/SMALL_SHADOW_CONTROL.json"),
                 "independent_budget_proof":artifact("budget/revision_002/RESULT.json")}
    binding=RAW/"oracle/NATIVE_BINDING.json"
    if binding.is_file():
        input_index["independent_native_binding_audit"]=pin(binding)
    limits={"max_faces":4096,"max_narrow_per_pair":16384,"max_work_units_per_pair":1179648,
            "cooperative_deadline_ns":30_000_000_000,"shadow_temporary_magnitude_bits":512}
    outcome={"schema":"m6-037-directional-bound-stage-one-v1","cycle_id":"M6-037-BVH-DIRECTIONAL-BOUND",
        "decision":"offline_no_go",
        "decision_basis":"Zero newly excluded roots in both directly checked scenes; no quantified savings or original work-prefix dominance. Timing perturbation failed in both shadow pairs.",
        "qualified_baseline":"original 032 retained","algorithm_prototype":0,"optimization_arms":0,
        "scope":"paired diagnostic runs of exact replay only; no ordinary product performance inference",
        "limits":limits,"native_preparation":{"launches":native["Blender_processes"],
            "launch_and_readback_QA_ns":native["sum_reported_launch_QA_wall_ns"],
            "by_operation":native["costs"],"blender_CPU":"unmeasured, parent CPU explicitly separate"},
        "checks":{"fixed_install_and_sources":"pass","native_source_and_immutable_saved_edit":"pass",
           "four_new_independent_truth_cases":"pass","canonical_witness_and_work_counts":"pass",
           "small_member_bound_and_equality":"pass","D48_incremental_exclusion":"fail_zero",
           "rotated_incremental_exclusion":"fail_zero","D48_diagnostic_wall_perturbation":"fail",
           "rotated_diagnostic_wall_perturbation":"fail","original_budget_dominance":"not_proved",
           "native_product_warm_and_edited_recompute":"not_run_stage_one_gate",
           "A_O_B_ordinary_GUI_matrix":"not_run_stage_one_gate",
           "unmodified_preflight_product_requests":"not_run_stage_one_gate",
           "additional_formal_controls_and_cancellation":"not_run_stage_one_gate"},
        "scenes":{name:scene(name) for name in ("D48","Rotated")},
        "inputs":"INPUTS.json","workload_repeats":0,"paid_calls":0,"model_sessions":0,
        "training":0,"deployments":0,"official_mutations":0}
    for name,value in (("INPUTS.json",input_index),("RESULTS.json",outcome)):
        with (HERE/name).open("x",encoding="utf8",newline="\n") as stream:
            json.dump(value,stream,ensure_ascii=False,indent=2)
            stream.write("\n")
    print(outcome["decision"])


if __name__=="__main__":
    main()
