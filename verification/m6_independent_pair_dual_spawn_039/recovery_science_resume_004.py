"""Admit the original 039 science schedule using the verified same-ETL preflight."""
from __future__ import annotations

import argparse
from pathlib import Path

from common import pin, read
import recovery_experiment as experiment
from recovery_run import bundle_for
from recovery_schedule import decide

RECOVERY = experiment.RECOVERY
RUN = RECOVERY / "live_science_004"
ADMISSION = RUN / "QUALIFIED_PREFLIGHT.json"
FROZEN_003 = RECOVERY / "live_resume_003"
PREVIOUS = RECOVERY / "preflight/PREFLIGHT.json"
FUSED = RECOVERY / "verify/offline_resume_003/FUSED_FINAL.json"
ORIGINAL_ETL = RECOVERY / "trace/generations/repair_003/slots/trace-preflight-S2/scheduling.etl"
INDEPENDENT = FROZEN_003 / "INDEPENDENT_RAW_CHECK.json"


def bind(ref):
    assert pin(ref["path"]) == ref
    return read(ref["path"])


def candidate():
    evidence = read(FROZEN_003 / "RAW_ORIGINAL_LIVE_EVIDENCE.json")
    assert evidence["original_preflight"] == pin(PREVIOUS)
    original = bind(evidence["original_preflight"])
    assert original["status"] == "fail" and original["formal_slots_consumed"] == 0
    source = bind(original["observed"])
    assert source["valid"] and source["consumed"] and source["trace_status"] == "fail"
    assert source["slot_id"] == "trace-preflight-S2" and source["arm"] == "S2"
    supervisor = bind(source["supervisor"])
    assert supervisor["valid"] and supervisor["job_zero_processes"] and supervisor["cleanup_ok"]
    assert supervisor["batch_state"]["solved"] == 2
    assert bind(evidence["original_fusion"])["reason"] == "ETL_parser_did_not_complete"
    exit_proof = bind(evidence["collector_exit"])
    assert exit_proof["cleanup_verified"] and exit_proof["original_process_exit_verified"]

    offline = read(FROZEN_003 / "RAW_OFFLINE_EVIDENCE.json")
    assert offline["original_raw_index"] == pin(FROZEN_003 / "RAW_ORIGINAL_LIVE_EVIDENCE.json")
    listed = {Path(item["path"]).resolve(): {k: item[k] for k in ("path", "sha256", "bytes")}
              for item in offline["files"]}
    fusion_ref = listed[FUSED.resolve()]
    recovered = bind(fusion_ref)
    assert recovered["status"] == "pass" and recovered["evidence_kind"] == "actual_raw_ETW_QPC"
    assert recovered["arm"] == "S2" and recovered["qualified_real_dual_core"]
    assert recovered["zero_loss_and_complete_parse"] and not recovered["sample_substitution"]
    recovered_sources = recovered["sources"]
    assert recovered_sources["etl_ref"] == pin(ORIGINAL_ETL) == offline["source_ETL"]
    assert recovered_sources["tasks"] == source["task_markers"] == offline["same_task_ledger"]
    for key in ("parse", "records_ref", "switches_ref", "threads_ref", "topology_ref", "collector_ref", "verifier"):
        assert pin(recovered_sources[key]["path"]) == recovered_sources[key]
    independent_ref = listed[INDEPENDENT.resolve()]
    independent = bind(independent_ref)
    assert independent["chain_discontinuities"] == 0 and independent["cswitch"] == recovered["source_switch_event_count"]
    ticks = recovered["different_core_overlap_ticks"]
    assert ticks > 0 and ticks == independent["distinct_core_overlap_ticks"]
    assert recovered["clock"]["frequency_hz"] == independent["clock_hz"] == experiment.QPF

    context = experiment.context()
    d48_ref, d48 = bundle_for("D48")
    assembly_ref, assembly = bundle_for("Assembly")
    assert d48["call_count"] == len(d48["tasks"]) == 47
    assert [len(d48["S2"]["workers"][str(i)]) for i in range(2)] == [24, 23]
    assert assembly["call_count"] == len(assembly["tasks"]) == 10
    next_slot = decide([], prerequisites={"frozen_inputs": True, "controls_passed": True,
        "trace_qualified": True, "second_asset_status": "no_eligible_second_asset"})["next_slot"]
    assert next_slot["slot_id"] == "D48/screen/1/A"
    return {"status": "pass", "schema": "m6-039-same-etl-preflight-admission-v1",
            "original_failed_preflight": evidence["original_preflight"], "original_consumed_slot": original["observed"],
            "original_capture": recovered_sources["etl_ref"], "same_task_markers": recovered_sources["tasks"],
            "recovered_fusion": fusion_ref, "independent_raw_recheck": independent_ref,
            "overlap_ticks": ticks, "qpc_frequency": experiment.QPF, "frozen_context": context,
            "D48": d48_ref, "Assembly": assembly_ref, "first_slot": next_slot,
            "used_existing_capture_only": True, "no_preflight_replacement_or_rerun": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "science"))
    args = parser.parse_args()
    admission = candidate()
    if args.action == "prepare":
        print(experiment.persist(ADMISSION, admission))
    else:
        assert read(ADMISSION) == admission
        import recovery_trace_client as trace
        assert trace.api.GENERATION == "science_004"
        trace.wait_ready()
        experiment.PRE = ADMISSION
        print(experiment.science())


if __name__ == "__main__":
    main()
