"""Compare fixed-direction filtering against all frozen practical endpoint misses."""
from collections import Counter
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from stage_common import (CYCLE, ENDPOINTS, CLASS_IDS, GATE_MINIMUM, HERE, PRIVATE, REAL,
    artifact, fingerprints, fresh, load_inputs, np, old, read, route_trial, verified_plan, verify)
from policies import build_policy
from projection import self_test


def check_workload(name, binding, recorded, out):
    freeze_path = verify(recorded["rows"])
    t = time.perf_counter()
    data = old.workload_for(name,binding)
    setup = old.prepare_workload(name,data)
    cold_s = time.perf_counter()-t
    policy = build_policy("P",data,require_binary32=True)
    observed, costs, traces = route_trial(name,data,setup,"P",policy=policy,trace=True)
    decisions = costs.pop("trace_filter_decisions")
    offset = 0
    all_equal = True
    zero_false = True
    rows, arrays = {}, {}
    with np.load(freeze_path,allow_pickle=False) as expected:
        for idx,trace in traces.items():
            pairs = expected[f"{idx}_pairs"]
            missed = expected[f"{idx}_missed"]
            exact = expected[f"{idx}_exact"]
            codes = expected[f"{idx}_codes"]
            needed = int(missed.sum())
            entries = decisions[offset:offset+needed]
            offset += needed
            decision_pairs = np.asarray([row[:2] for row in entries],dtype=np.int64).reshape(-1,2)
            accepted = np.asarray([row[2] for row in entries],dtype=bool)
            false = accepted & ((codes[missed] != CLASS_IDS["empty"]) | ~exact[missed])
            final_exact = int(trace["exact"].sum())
            consistent = (np.array_equal(decision_pairs,pairs[missed])
                and np.array_equal(trace["pairs"],pairs) and np.array_equal(trace["codes"],codes)
                and int(exact.sum())-final_exact == int(accepted.sum()))
            all_equal &= consistent
            zero_false &= not bool(false.any())
            condition = recorded["candidate_order"][idx]
            rows[condition] = dict(broad_requests=len(pairs), original_hits=int(len(pairs)-needed), original_misses=needed,
                original_exact_calls=int(exact.sum()), original_exact_empty_calls=int((exact & (codes==CLASS_IDS["empty"])).sum()),
                final_exact_calls=final_exact, strict_certified_empty=int(accepted.sum()), false_exclusions=int(false.sum()),
                strict_opportunity_fraction=float(accepted.sum()/exact.sum()) if exact.any() else None,
                reason_counts=dict(Counter(row[3] for row in entries)), all_measured_rows_equal=bool(consistent))
            arrays[f"{idx}_miss_pairs"] = decision_pairs
            arrays[f"{idx}_certified"] = accepted
            arrays[f"{idx}_false"] = false
    outprint = fingerprints(observed)
    native_equal = (outprint == recorded["expected_native_fingerprints"] and
        old.fingerprint(setup["base"]) == recorded["expected_base_fingerprint"] and setup["scope"] == recorded["scope"])
    all_equal &= native_equal and offset == len(decisions)
    path = out/(name+".npz")
    with path.open("xb") as stream:
        np.savez_compressed(stream,**arrays)
    metrics = dict(scope=setup["scope"], same_normalized_scope_and_fingerprints=native_equal,
        same_ordered_narrow_rows=bool(all_equal), zero_false_exclusions=bool(zero_false),
        exact_fingerprints=outprint, independent_named_witnesses_covered=recorded["known_021_witnesses"],
        rows=rows, cold_prepare_wall_s=cold_s, costs=costs, proof_telemetry=policy.telemetry(), decisions=artifact(path))
    print({"name":name,"rows":rows,"equal":all_equal and zero_false},flush=True)
    return metrics


def main():
    t=time.perf_counter()
    plan=verified_plan()
    capture_ref=PRIVATE/"endpoint_capture/MANIFEST.json"
    baseline=read(capture_ref)
    verify(baseline["plan"])
    verify(baseline["implementation"])
    inputs=load_inputs(verify_sources=True)
    load_s=time.perf_counter()-t
    out=PRIVATE/"preflight"
    out.mkdir(parents=True,exist_ok=False)
    source_pins=[artifact(HERE/p) for p in ("stage_common.py","projection.py","policies.py","preflight.py","measure.py")]
    start=time.perf_counter()
    fixtures=self_test()
    fixtures_s=time.perf_counter()-start
    result={name:check_workload(name,inputs,baseline["workloads"][name],out) for name in ENDPOINTS}
    equivalent=all(r["same_ordered_narrow_rows"] and r["zero_false_exclusions"] for r in result.values())
    meaningful=all((result[name]["rows"]["smooth"]["strict_opportunity_fraction"] or 0)>=GATE_MINIMUM for name in REAL)
    gate=(equivalent and meaningful)
    path=fresh(out/"GATE.json",dict(cycle_id=CYCLE,status=("phase2_authorized_by_frozen_opportunity" if gate else
        "stop_endpoint_equivalence_failed" if not equivalent else "stop_no_meaningful_fixed_opportunity"),
        gate=gate,equivalent=equivalent,meaningful_fixed_opportunity=meaningful,
        old_asset_read_and_verification_wall_s=load_s,analytic_fixtures=fixtures,analytic_fixture_wall_s=fixtures_s,
        frozen_plan=artifact(PRIVATE/"ENDPOINT_PLAN.json"),capture=artifact(capture_ref),code=source_pins,
        proof_decision_rule=plan["decision_rule"], work=result))
    print(path["sha256"],flush=True)
    return 0 if equivalent else 2


if __name__=="__main__":
    raise SystemExit(main())
