"""Compare exact original arm receipts and seal the offline decision after legal S1 only."""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
from pathlib import Path

from evidence import HERE, RAW, SOURCE, encode, pin, read


ORACLE_037=Path("D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/oracle")
ORIGINAL_AUDIT=Path("D:/HumanEye/runs/M6-036-POST032-PROFILE/slots/d48_A_01/D48/client/AUDIT.jsonl")


def workload_truth(name,phase):
    if name=="D48":
        case="d48_actual_edited" if phase=="edited" else "d48_actual_cold"
        path=ORACLE_037/case/"RESULT.json"
        oracle=read(path)
        expected=oracle["winner_fraction_oracle"]
        return ([oracle["strict_unique_global_winner"]],expected["correctly_rounded_distance_m"],
                Fraction(expected["distance_squared"]),pin(path),None)
    path=RAW/"archive/ASSEMBLY_TRUTH.json"
    oracle=read(path)
    return (oracle["nearest_names"],oracle["global_distance_m"],
            Fraction(oracle["global_distance_squared"]),pin(path),{
              row["object_id"]:Fraction(row["distance_squared"]) for row in oracle["retained_pair_truth"]})


def comparable_public(data):
    return encode({key:value for key,value in data.items() if key!="trace_id"})


def exact_key(row):
    x,y,scale=row
    return Fraction(x,y)*Fraction(2)**scale


def baseline_036_pairs():
    events=[json.loads(line) for line in ORIGINAL_AUDIT.read_bytes().splitlines()]
    event,=[e for e in events if e["event"]=="observe" and e.get("task_work",{}).get("kernel_calls")==47]
    return event["task_work"]["pairs"]


def details(row):
    audit=row["original_observations"]
    assert len(audit)==1
    return audit[0]["task_work"]


def quantitative_distribution(full_ns):
    if not full_ns:
        return {"count":0}
    values=sorted(full_ns)
    m=len(values)
    q=lambda f:values[min(m-1,round((m-1)*f))]
    total=sum(values)
    return {"count":m,"min_ns":values[0],"p50_ns":q(.50),"p95_ns":q(.95),"max_ns":values[-1],"sum_ns":total,
            "ideal_kernel_only_lower_bound_ns":{"two":max(values[-1],total/2),"four":max(values[-1],total/4)},
            "ideal_bound_scope":"hypothetical profile lower bound; no admissible two- or four-job window"}


def process_trace(w):
    active=0
    peak=0
    changes=[]
    for event in w["events"]:
        if event["event"]=="pair":
            assert event["terminal"]=="accepted"
            changes.extend(((event["started"]["started_ns"],1),(event["finished"]["finished_ns"],-1)))
    for tick,step in sorted(changes):
        active+=step
        assert active>=0
        peak=max(peak,active)
    assert not active
    return peak


def phase(name,tag,label):
    root=RAW/"slots"/name/tag
    case_paths={arm:root/arm/label for arm in ("A","S1")}
    a,b=[read(path/"RUN.json") for path in case_paths.values()]
    audit=[read(path/"AUDIT_BINDING.json") for path in case_paths.values()]
    aw,bw=[details(value) for value in audit]
    assert aw==bw
    assert a["capture_count"]==b["capture_count"]==1
    assert a["host"][0]["generation"]==b["host"][0]["generation"]
    assert a["host"][0]["capture_sha256"]==b["host"][0]["capture_sha256"]
    assert comparable_public(a["public"])==comparable_public(b["public"])
    assert bool(a["pair_cache_prefix"])==(label!="warm")
    for pair in a["work"]+b["work"]:
        assert pair["result_valid"] is True and not pair["unknown_reason"]
    assert len(a["work"])==len(b["work"])
    for x,y in zip(a["work"],b["work"]):
        for key in ("left","right","work","exact_rank_key","distance_m","pair_cache_bypass","key"):
            assert x.get(key)==y.get(key),(name,label,key)
    def clean(seq):
        return [{k:v for k,v in row.items() if k!="diagnostic_key_and_state_ns"} for row in seq]
    assert clean(a["pair_cache_prefix"])==clean(b["pair_cache_prefix"])
    miss=aw["kernel_calls"]
    confirmed_hits=sum(row.get("hit") is True for row in a["pair_cache_prefix"])
    bypass=sum(row.get("pair_cache_bypass") is True for row in a["work"])
    assert not bypass
    calculations=[row for row in a["work"] if "compute_wall_ns" in row]
    assert len(calculations)==miss
    real_narrow=[row for row in calculations if row["work"]["surface_work"]["narrow_phase_pairs"]>0]
    cases=workload_truth(name,label)
    nearest=[item["name"] for item in a["public"]["nearest_objects"]]
    assert nearest==cases[0] and a["public"]["distance_m"]==cases[1]
    if label!="warm":
        assert min(exact_key(row["exact_rank_key"]) for row in a["work"])==cases[2]
        if cases[4]:
            assert {row["right"]:exact_key(row["exact_rank_key"]) for row in a["work"]}==cases[4]
        elif label=="cold":
            assert aw["pairs"]==baseline_036_pairs()
    spawn=b["worker"]
    c=spawn["counts"]
    assert c=={"dispatched":miss,"started":miss,"completed":miss,"accepted":miss,"discarded":0}
    cleanup=spawn["cleanup"]
    if miss:
        assert cleanup["joined"] and cleanup["ipc_closed"] and cleanup["process_handle_closed"]
        assert cleanup["exit_code"]==0 and cleanup["stop_ack"]["jobs_entered"]==miss
        assert not cleanup["force_terminated_owned_only"]
        assert len({event["binding"]["absolute_monotonic_deadline_hex"] for event in spawn["events"] if event["event"]=="pair"})==1
    else:
        assert not cleanup and not spawn["events"]
    assert process_trace(spawn)==int(bool(miss))
    rp=[e for e in spawn["events"] if e["event"]=="pair"]
    ready=next((e for e in spawn["events"] if e["event"]=="ready"),None)
    return {"phase":label,"raw":{arm:pin(path/"RUN.json") for arm,path in case_paths.items()},
      "result":{"status":"complete","focal":a["public"]["focal"]["name"],"winning_objects":nearest,
                "distance_m":cases[1],"independent_truth":cases[3],"full_public_geometry_and_cache_prefix_equal":True},
      "path":{"captured_once_per_arm":True,"result_cache_hit":aw["result_cache_hit"],"pair_cache_hits":confirmed_hits,
                "actual_precision_misses":miss,"positive_narrow_misses":len(real_narrow),
                "cache_bypasses":bypass,"unknown":len(a["public"]["unresolved"]),
                "case_full_cover":a["public"]["coverage"],
                "real_pair_evictions_during_phase":sum(len(row["evictions"]) for row in a["pair_cache_prefix"]),
                "final_pair_byte_total":a["pair_cache_prefix"][-1]["after"]["pair_bytes"] if a["pair_cache_prefix"] else None},
      "timing":{"A_business_ns":a["assembled_business_ns"],"S1_business_ns":b["assembled_business_ns"],
                "A_to_join_ns":a["lifecycle_to_join_ns"],"S1_to_join_ns":b["lifecycle_to_join_ns"],
                "business_difference_ns":b["assembled_business_ns"]-a["assembled_business_ns"],
                "A_parent_cpu_ns":a["parent_cpu_ns"],"S1_parent_cpu_ns":b["parent_cpu_ns"],
                "S1_full_worker_cpu_ns":cleanup["cpu_full_process_ns"] if miss else 0,
                "S1_spawn_to_ready_ns":ready["spawn_to_ready_ns"] if ready else 0,
                "S1_worker_import_ns":ready["handshake"]["import_ns"] if ready else 0,
                "S1_worker_import_cpu_ns":ready["handshake"]["import_cpu_ns"] if ready else 0,
                "S1_worker_kernel_ns":sum(event["finished"]["kernel_ns"] for event in rp),
                "S1_worker_kernel_cpu_ns":sum(event["finished"]["kernel_cpu_ns"] for event in rp),
                "S1_parent_pack_ns":sum(event["encode_ns"] for event in rp),
                "S1_parent_accept_decode_ns":sum(event["receive_validate_decode_ns"] for event in rp),
                "S1_worker_decode_ns":sum(event["started"]["decode_ns"] for event in rp),
                "S1_parent_send_ns":sum(event["send_ns"] for event in rp),
                "S1_wait_for_result_contains_worker_compute_ns":sum(event["wait_to_result_ns"] for event in rp),
                "S1_cleanup_ns":cleanup["cleanup_ns"] if miss else 0,
                "application_tx_bytes":sum(event["tx_bytes"] for event in rp),"application_rx_bytes":sum(event["rx_bytes"] for event in rp)},
       "A_compute_distribution":quantitative_distribution([row["compute_wall_ns"] for row in calculations]),
       "S1_kernel_distribution":quantitative_distribution([e["finished"]["kernel_ns"] for e in rp]),
       "worker_lifecycle_counts":c,"maximum_active_worker_kernels":process_trace(spawn)}


def group_result(name,tag):
    arms={}
    for arm in ("A","S1"):
        cast=RAW/"slots"/name/tag/arm
        aux=read(cast/"RESULT.json")
        assert aux["status"]=="pass" and not aux["post_slot_active_children"]
        startup=read(cast/"STARTUP.json")
        assert startup["identity"]["source_sha256"]==SOURCE and startup["identity"]["production_mode"]
        mem=read(cast/"RESOURCES.json")
        assert mem["peak_is_sampled_not_sum_of_process_peaks"]
        good=[row for row in mem["samples"] if row["simultaneous_working_set_sample_bytes"] is not None]
        assert good
        peak=max(good,key=lambda r:r["simultaneous_working_set_sample_bytes"])
        outer=RAW/"schedule"/tag/(name+"_"+arm+"_EXIT.json")
        exit=read(outer)
        assert exit["exit_code"]==0
        arms[arm]={"startup":pin(cast/"STARTUP.json"),"resources":pin(cast/"RESOURCES.json"),
                   "outer":pin(outer),"spawn_to_all_processes_reaped_ns":exit["start_to_parent_reap_ns"],
                   "outer_pid_cpu_ns":exit["process_handle_cpu_ns"],"parent_pid":startup["pid"],
                   "parent_cpu_os_before_result_ns":mem["parent_full_process_cpu_observed_ns"],
                   "peak_observed_group_bytes":peak["simultaneous_working_set_sample_bytes"],
                   "peak_sample_width_ns":peak["closed_ns"]-peak["opened_ns"],
                   "usable_samples":len(good),"incomplete_samples":len(mem["samples"])-len(good),
                   "physical_core_assignment":"not traced; allowed logical mask and sampled process CPU are available"}
    rows={phase_name:phase(name,tag,phase_name) for phase_name in ("cold","warm","edited") if (RAW/"slots"/name/tag/"A"/phase_name).exists()}
    delta=arms["S1"]["peak_observed_group_bytes"]-arms["A"]["peak_observed_group_bytes"]
    assert rows["cold"]["path"]["actual_precision_misses"]>=4 and rows["cold"]["path"]["positive_narrow_misses"]>=4
    assert not rows["warm"]["worker_lifecycle_counts"]["dispatched"] and rows["warm"]["path"]["result_cache_hit"]
    return {"cold_precision_qualification":"pass sequential admissions","proved_concurrent_misses":0,
            "phases":rows,"arms":arms,"S1_minus_A_sampled_peak_bytes":delta,
            "resource_512_MiB_screen_pass":delta<=512*1024*1024,
            "total_child_cpu_ns":sum(row["timing"]["S1_full_worker_cpu_ns"] for row in rows.values())}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag",default="initial")
    parser.add_argument("--fault-tag",default="initial")
    args=parser.parse_args()
    refs={"capture":pin(RAW/"capture/INPUTS.json"),"install":pin(RAW/"install/IDENTITY.json"),
          "second_family_plan":pin(RAW/"archive/ASSEMBLY_FROZEN.json"),
          "second_family_truth":pin(RAW/"archive/ASSEMBLY_TRUTH.json"),
          "admission_gate":pin(RAW/"admission/ADMISSION_FINAL_GATE.json"),
          "extra_deadlines":pin(RAW/"admission/deadlines/attempt_001/RESULT.json"),
          "physical_worker":pin(RAW/"worker_controls/initial/RESULT.json"),
          "original_entry_worker_faults":pin(RAW/"entry_faults"/args.fault_tag/"RESULT.json")}
    assert all(read(refs[key]["path"])["status"]=="pass" for key in ("install","physical_worker","original_entry_worker_faults"))
    data={name:group_result(name,args.tag) for name in ("D48","Assembly")}
    d48=data["D48"]["phases"]
    assert d48["cold"]["path"]["actual_precision_misses"]==47 and d48["edited"]["path"]["actual_precision_misses"]==47
    # Entire generation changed in this saved-state replay; no fake unaffected-
    # object hit is created just because non-edited native meshes are equal.
    result={"cycle_id":"M6-038-NEAREST-WINDOWS-SPAWN","decision":"no_go_semantics",
            "source_sha256":SOURCE,"checks":{"frozen_two_distinct_archives":"pass","physical_S1_and_all_cleanup":"pass",
              "same_offline_public_and_cache_semantics":"pass","multi_job_admission":"fail_nearest_before_after_expiry_and_failure",
              "S2":"not_admissible_zero_dispatched","S4":"not_admissible_zero_dispatched",
              "scan_regression_original_serial":"pass", "ordinary_Blender_performance":"not_run_outside_authorization",
              "second_scene_edit":"not_run_no_same_pose_saved_edit",
              "later_expansion":"not_run_fails_admission","actual_client_cancellation":"not_run"},
            "inputs":"INPUTS.json","groups":data,"worker_recommendation":None,
            "cost_scope":"one paired Windows cold-context offline sample per case; no clean product stdio socket timing inference",
            "models":0,"training":0,"paid_calls":0,"Blender_processes_started":0,"deployment":0,"remote_push":0}
    for filename,value in (("INPUTS.json",refs),("RESULTS.json",result)):
        with (HERE/filename).open("x",encoding="utf8",newline="\n") as out:
            json.dump(value,out,indent=2,ensure_ascii=False,allow_nan=False)
            out.write("\n")
    print(result["decision"])


if __name__=="__main__":
    main()
