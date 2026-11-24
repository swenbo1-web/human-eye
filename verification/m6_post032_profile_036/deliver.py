"""Build the fixed summary and evidence inventory from the completed 036 receipts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil

import run


def ref(path):
    with path.open("rb") as source:
        digest=hashlib.file_digest(source,"sha256").hexdigest()
    return {"path":str(path.resolve()),"bytes":path.stat().st_size,"sha256":digest}


def readonly_copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists():
        assert ref(src)["sha256"]==ref(dst)["sha256"], dst
    else:
        shutil.copyfile(src,dst)
    return ref(dst)


def brief(load):
    rows=[]
    for record in load["rows"]:
        timing=record["timing"]
        rows.append({"phase":record["step"],"mcp_request_id":timing["id"],
                     "request_id":record["telemetry"]["request_id"],"trace_id":record["telemetry"]["trace_id"],
                     "business_ns":timing["business_ns"],"first_usable_fact_ns":record["first_usable_fact_ns"],
                     "exclusive_ns":record["exclusive"],"unpublished_seam_ns":record["clock_residual_ns"],
                     "stdio":{"tx_bytes":timing["tx_bytes"],"rx_bytes":timing["rx_bytes"]},
                     "ordinary_tcp_requests":record["native_business_requests"],
                     "native_images":record["image_native_block_count"],
                     "work":record["work_summary"],"public_truth_scope":load["load"],
                     "cpu_s":{k:record["counters_after"][k]["cpu_s"]-record["counters_before"][k]["cpu_s"]
                              for k in ("host","product")},
                     "peak_working_set_bytes":{k:record["counters_after"][k]["peak_working_set_bytes"]
                                                for k in ("host","product")}})
    return {"status":load["status"],"raw_status":load["original_harness_status"],
            "raw_receipt":load["original_capture_result"],"owned_source":load["scene_verified"],
            "blender_ready":load["blender_ready"],"product_pid":load["product_pid"],
            "native":load["native_rpc"],"lifecycle_ns":load["sequence_clocks"],
            "last_generation":load["resident_after"]["resource_generation"],
            "native_residency_counters_sequence":load["resident_after"]["work"],
            "native_final_scoped_capture_lease":load["resident_after"]["lease"],
            "shutdown":load["normal_shutdown"],"rows":rows}


def assemble():
    p=run.HERE
    raw=run.RAW
    baseline_receipt=raw/"install/baseline_identity/RESULT.json"
    baseline=run.read(baseline_receipt)
    assert baseline["installation"]["source_sha256"]==run.SOURCE
    primary_path=raw/"slots/main_03/RECONCILED.json"
    primary=run.read(primary_path)
    load_summaries={load["load"]:brief(load) for load in primary["loads"]}
    probe_path=raw/"slots/D48_PAIR_COMPARISON.json"
    diagnostic=run.read(probe_path)
    assert diagnostic["status"]=="equivalent" and not diagnostic["perturbation_fully_passed"]
    qa_paths=[p/"private/inputs"/name for name in ("QA.json","BLEND_INVENTORY.json","CONTRACT.md","frozen_oracle.py")]
    pinned_qa={path.name:readonly_copy(path,raw/"independent_oracle"/path.name) for path in qa_paths}
    for source in sorted((p/"offline_analysis").rglob("*")):
        if source.is_file():
            readonly_copy(source,raw/"historical_readonly"/source.relative_to(p/"offline_analysis"))
    diff=readonly_copy(raw/"diagnostic/DIAGNOSTIC.patch",p/"DIAGNOSTIC.patch")
    after=raw/"preflight/after_all_WINDOW.json"
    assert run.read(after)["status"]=="available"
    target=diagnostic["target_preparation"]
    y=load_summaries["Yanyite"]["rows"]
    cold_pair=diagnostic["rows"][0]
    outcome={
        "schema":"m6-036-profile-outcome-v1","cycle_id":run.CYCLE,"decision":"insufficient_evidence",
        "decision_reason":"Measured reusable D48 target preparation is too small. Dominant traversal and changed-box selection are not isolated into proven removable time; diagnostic warm perturbation exceeded the frozen gate.",
        "recording_counts":{"initial_workloads":3,"main_ordinary_queries":7,"supplementary_D48_paired_series":1,
                            "paired_ordinary_queries":4,"total_business_requests":11,"algorithm_candidates":0,
                            "probe_adjustments":0,"models":0,"training":0,"paid_API":0,"deployments":0},
        "checkpoint_status":{
           "baseline_installation":"pass","ordinary_GUI_host":"pass","primary_data_after_offline_association":"pass",
           "independent_geometric_oracle":"pass","diagnostic_installation_and_static_algorithm":"pass",
           "diagnostic_facts_routes_cache_and_full_work_counters":"pass",
           "diagnostic_cold_perturbation":"pass","diagnostic_warm_perturbation":"fail",
           "D48_single_object_edit_restore":"not_run_no_prequalified_saved_edit_fixture",
           "continuous_surface_scan_and_nonconvex_closed":"not_run_not_triggered",
           "Yanyite_native_substage_probe":"not_run_single_supplement_used_on_D48",
           "optimization_037":"not_run"},
        "baseline_identity":{"receipt":ref(baseline_receipt),"version":"9.7.2+b32g",
            "git":baseline["installation"]["baseline_commit"],"source_sha256":run.SOURCE,"source_files":143,
            "wheel_and_install_mirror":baseline["installation"]["wheel_sources_equal_installation"]},
        "host_qualification":{"postflight":ref(after),"blender":"5.2","background":False,
            "original_addon_sha256":"c836e1e7f9a7177e0101abeb9b34d80103e194dcdec8d086deb0bd9251451767",
            "loopback":True,"ordinary_queue":True,"experimental_QA_outside_business":True},
        "diagnostic_identity":{"install":diagnostic["install"],"patch":diff,
             "static_equivalence":ref(raw/"diagnostic/STATIC_ALGORITHM_EQUIVALENCE.json")},
        "ordinary_live":load_summaries,
        "primary_reconciled":ref(primary_path),
        "diagnostic_pair":{"receipt":ref(probe_path),"rows":diagnostic["rows"],
             "phase_exclusive_ns":diagnostic["phase_exclusive_ns"],"frame_groups":diagnostic["frame_groups"],
             "target_preparation":target,"A_lifecycle_ns":diagnostic["baseline"]["sequence_clocks"],
             "P_lifecycle_ns":diagnostic["diagnostic"]["sequence_clocks"]},
        "hotspots":[
            {"stage":"request-local reusable Target preparation","workload":"D48 cold","sample_count":47,
             "exclusive_time_ms":target["observed_ceiling_before_overhead_ns"]/1e6,
             "exclusive_fraction":target["observed_fraction_of_diagnostic_cold"],"repeat_count":target["left_potential_reuses"],
             "identity_evidence":"same Target instance/order/frame matrix, common origin and dyadic exponent 55, same unchanged resident resource within P",
             "already_cached":"result fully cached on genuine repeat; cold preparation uncached",
             "removable_work":"at most 46 repetitions of left-side admit/frame/root, first retained",
             "optimistic_saving_ms":target["observed_ceiling_before_overhead_ns"]/1e6,
             "new_cost_estimate":"unknown, would add key validation, retained buffers and lifecycle maintenance",
             "risk":"cold P passed the timing screen; warm failed. Subject to proper budget/credit isolation and numerical binding.",
             "decision":"below_detection_and_end_to_end_gate"},
            {"stage":"traversal including leaf, plane, witness projection and narrow phase","workload":"D48 cold","sample_count":47,
             "exclusive_time_ms":diagnostic["phase_exclusive_ns"]["traversal_tree"]/1e6,
             "exclusive_fraction":diagnostic["phase_exclusive_ns"]["traversal_tree"]/cold_pair["diagnostic_business_ns"],
             "repeat_count":0,"identity_evidence":"47 distinct right-hand meshes; same source frame",
             "already_cached":"whole result hit on natural repeat","removable_work":"not measured; strict object AABB excludes 0/47",
             "optimistic_saving_ms":None,"new_cost_estimate":"unmeasured",
             "risk":"necessary exact obligations and optional heap tail are still pooled; no tail-specific wall time",
             "decision":"insufficient_evidence"},
            {"stage":"resident host closed-box changed region","workload":"Yanyite low","sample_count":1,
             "exclusive_time_ms":None,"enclosing_host_time_ms":y[2]["exclusive_ns"]["host"]/1e6,
             "exclusive_fraction":None,"repeat_count":1,"identity_evidence":"same document/instances/resource revision; hidden Cube, source row domain unchanged",
             "already_cached":"same-box compact lease and resident whole meshes; changed-box selection executed",
             "removable_work":"no separate selector/compaction timing, whole RPC is only a broad upper envelope",
             "optimistic_saving_ms":None,"new_cost_estimate":"unmeasured indexing/vectorized selection and generation validation",
             "risk":"one observed transition, net amortization unknown","decision":"insufficient_evidence"},
            {"stage":"surface shared preparation and warm result","workload":"G60_D12","sample_count":2,
             "exclusive_time_ms":0,"exclusive_fraction":0,"repeat_count":0,
             "identity_evidence":"same original 12-object fixture, both cold paired facts, resident same generation",
             "already_cached":True,"removable_work":"already reused by the original cold closed→surface path and natural warm",
             "optimistic_saving_ms":0,"new_cost_estimate":"not applicable","risk":"no nonconvex or linear case inferred",
             "decision":"no_repeat_in_targeted_preparation"}],
        "evidence":{"inputs":ref(p/"INPUTS.json"),"independent_oracle":pinned_qa,
                    "history":ref(raw/"historical_readonly/EVIDENCE.json"),
                    "main_engineering_failure_slots":ref(raw/"slots/main_02/RESULTS.json"),
                    "main_original_status_before_offline_reconciliation":ref(raw/"slots/main_03/RESULTS.json"),
                    "peer_inactive_gate_initial_read":ref(raw/"preflight/main_01_PEER.json")},
        "unmeasured":["native business TCP byte counts and pure network RTT", "host per-stage acquisition/selection/encoding wall times in this build",
                      "full scoped source membership versus preparation/traversal split", "D48 per-leaf narrow time versus branch/heap/optional projection time",
                      "policy-quality and savings of any changed algorithm"]
    }
    return outcome


def seal():
    raw=run.RAW
    manifest=raw/"sealed/RAW_EVIDENCE.json"
    pointer=run.HERE/"EVIDENCE.json"
    assert not manifest.exists() and not pointer.exists()
    manifest.parent.mkdir(parents=True,exist_ok=True)
    members=[]
    for path in sorted(raw.rglob("*")):
        if path.is_file() and path.parent!=manifest.parent:
            a=ref(path)
            assert Path(a["path"]).is_relative_to(raw.resolve())
            members.append({"relative_path":path.relative_to(raw).as_posix(),"bytes":a["bytes"],"sha256":a["sha256"]})
    assert len(members)>300
    body={"cycle_id":run.CYCLE,"raw_root":str(raw),"count":len(members),"bytes":sum(m["bytes"] for m in members),
          "paths":members,"scope":"completed evidence before handoff; sealed/ itself excluded"}
    run.save(manifest,body)
    for m in members:
        a=ref(raw/m["relative_path"])
        assert a["sha256"]==m["sha256"] and a["bytes"]==m["bytes"],m["relative_path"]
    product={"cycle_id":run.CYCLE,"raw_manifest":ref(manifest),"objects":len(members),
             "evidence_bytes":body["bytes"],"verified_all":True,
             "main":ref(raw/"slots/main_03/RECONCILED.json"),"diagnostic":ref(raw/"slots/D48_PAIR_COMPARISON.json"),
             "results":ref(run.HERE/"RESULTS.json"),"report":ref(run.HERE/"REPORT.md")}
    run.save(pointer,product)
    return product


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seal",action="store_true")
    args=parser.parse_args()
    if args.seal:
        print(json.dumps(seal(),ensure_ascii=False))
    else:
        out=run.HERE/"RESULTS.json"
        run.save(out,assemble())
        print(json.dumps(ref(out),ensure_ascii=False))
