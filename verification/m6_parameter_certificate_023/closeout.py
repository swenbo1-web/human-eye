"""Verify and index 023 private receipts without copying protected geometry."""
import hashlib
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage_common import BASE, CONTRACT, CYCLE, HERE, PRIVATE, REAL, fresh, read, verify


def record(path):
    path = Path(path)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream,"sha256").hexdigest()
    return dict(path=path.relative_to(HERE).as_posix(),bytes=path.stat().st_size,sha256=digest)


def check_ref(ref, pins):
    path = Path(ref["path"])
    pin = pins[path.relative_to(HERE).as_posix()]
    if any(pin[key] != ref[key] for key in ("bytes","sha256")):
        raise ValueError("phase-two evidence reference changed: " + str(path))
    return path


def compact_waves(packet, fingerprints):
    metrics = {}
    for mode in "BPI":
        rows = [row for row in packet["route_trials"] if row["mode"] == mode]
        if len(rows) != 3 or any(row["fingerprints"] != fingerprints for row in rows):
            raise ValueError("paired route denominator or fingerprint changed")
        first = rows[0]
        fields = ["exact_predicate_calls","cache_hits","cache_misses","certified"]
        counts = {key:first[key] for key in fields}
        if any(any(row[key] != counts[key] for key in fields) for row in rows):
            raise ValueError("route geometry work changed between repeated trials")
        stage = {name:statistics.median(row["route"][name] for row in rows) for name in (
            "cache_and_refit_wall_s","traversal_wall_s","classify_and_assemble_wall_s")}
        root, qualification = {}, None
        if mode != "B":
            policies = [row["policy"] for row in rows]
            root = dict(counts=policies[0]["counts"],
                point_projection_prep_median_s=statistics.median(row["point_projection_prep_wall_s"] for row in policies),
                segment_prep_median_s=statistics.median(row["segment_prep_wall_s"] for row in policies))
            if mode == "I":
                segment = policies[0]["segment"]
                qualification = dict(ready=segment["ready"],fallback=segment["fallback_reason"],
                    sample_rounding_error_bound=segment["stage_proof"].get("rounding_error_bound_source_units"),
                    binding_sha256=segment["binding_sha256"])
        metrics[mode] = dict(counts,**root,segment_support=qualification,
            accounted_wall_median_s=statistics.median(row["accounted_wall_s"] for row in rows),
            accounted_CPU_median_s=statistics.median(row["accounted_CPU_s"] for row in rows),
            route_phase_medians_s=stage)
    return metrics


def parameter_index(pins):
    target = PRIVATE/"parameter/v1"
    frozen_path = target/"WORKLOAD_FREEZE.json"
    if not frozen_path.exists():
        return {"status":"not_run"}
    frozen = read(frozen_path)
    if frozen["status"] != "parameter_workloads_frozen":
        return dict(status=frozen["status"], frozen=record(frozen_path))
    gate_path = target/"correctness/GATE.json"
    timing_path = target/"timings/RECEIPT.json"
    if not gate_path.exists() or not timing_path.exists():
        return dict(status="no_qualified_paired_result",frozen=record(frozen_path),
            correctness=record(gate_path) if gate_path.exists() else None)
    gate, timing = read(gate_path), read(timing_path)
    if not gate["all_A_B_P_I_complete_stable_maps_equal"] or timing["status"] != "parameter_timing_completed":
        raise ValueError("phase-two comparison did not close")
    out = {}
    for pose in REAL:
        input_data = frozen["workloads"][pose]
        correct = gate["workloads"][pose]
        check_ref(input_data["archive"],pins)
        measured = read(check_ref(timing["workloads"][pose],pins))
        details = read(check_ref(correct["receipt"],pins))
        check_ref(details["reference"],pins)
        if measured["scope"] != correct["scope"] or not all(correct["equal"].values()):
            raise ValueError("phase-two comparison scope changed")
        stable = details["route_costs"]["B"]["stable_result_summaries"]
        out[pose] = dict(scope=correct["scope"],proof_fingerprints=correct["expected_fingerprints"],
            summary_by_sample=[dict(verdict=row["verdict"],counts=row["counts"],fully_stable=row["complete_stable_scope"]) for row in stable],
            sampling_validation=input_data["validation"],candidate_tensor=input_data["array_identities"]["vertices"],
            paired=measured["paired"],routes=compact_waves(measured,correct["expected_fingerprints"]),
            shared_prepare={key:measured[key] for key in ("common_prepare_wall_s","baseline_complete_wall_s",
                "tree_prepare_wall_s","dirty_shared_prepare_wall_s")}, isolated_peak_working_set_bytes={})
        for mode in "BPI":
            mem = read(target/"memory"/(mode+"_"+pose)/"RECEIPT.json")["workloads"][pose]
            out[pose]["isolated_peak_working_set_bytes"][mode] = mem["memory"]["peak_working_set_bytes"]
    return dict(status="equivalent_and_timed",frozen=record(frozen_path),correctness=record(gate_path),
        raw_timings=record(timing_path), workloads=out,
        load_costs=dict(correctness=gate["input_loading"],benchmark=timing["input_loading"]),
        policy_import=timing["shared_policy_code_import"])


def main():
    capture_file = PRIVATE/"endpoint_capture/MANIFEST.json"
    gate_file = PRIVATE/"preflight/GATE.json"
    capture = read(capture_file)
    gate = read(gate_file)
    for ref in [gate["frozen_plan"],gate["capture"],*gate["code"]]:
        verify(ref)
    endpoints = {}
    for name,row in gate["work"].items():
        verify(capture["workloads"][name]["rows"])
        verify(row["decisions"])
        endpoints[name] = {key:row[key] for key in ("scope","same_normalized_scope_and_fingerprints",
            "same_ordered_narrow_rows","zero_false_exclusions","exact_fingerprints","rows","independent_named_witnesses_covered")}
        if row["scope"] != capture["workloads"][name]["scope"]:
            raise ValueError("endpoint denominator mismatch")
    processes = {}
    for p in sorted((PRIVATE/"processes").glob("*/PROCESS.json")):
        row = read(p)
        verify(row["stdout"])
        verify(row["stderr"])
        processes[p.parent.name] = dict(wall_s=row["wall_s"],status=row["status"],receipt=record(p))
    files = [record(p) for p in sorted(PRIVATE.rglob("*")) if p.is_file()]
    pins = {item["path"]:item for item in files}
    result = dict(cycle_id=CYCLE,contract=CONTRACT,base=BASE,
        endpoints=endpoints,endpoint_gate=gate["status"],configured_real_poses=REAL,
        endpoint_plan=record(PRIVATE/"ENDPOINT_PLAN.json"),endpoint_capture=record(capture_file),
        endpoint_result=record(gate_file),sources=[record(p) for p in sorted(HERE.glob("*.py"))],
        parameter=parameter_index(pins),processes=processes,private_evidence=files)
    print(fresh(HERE/"INDEX.json",result)["sha256"])


if __name__ == "__main__":
    main()
