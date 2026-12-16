"""Evaluate pairs from this study and precommit an independent point check.

Trusted sealed runs only. The comparison never exports a token, creates a
target, asserts health or modifies production code. Separate from follow.py.
"""
from pathlib import Path
import json
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import host_audit
from compare_estimates import compare, require
from host_lab import load, save, pin
from off_axis_geometry import CASES


def audit(folder):
    results = load(folder/"RUN.json")
    meta = json.loads(host_audit.raw(results["inputs"]))
    plans = json.loads(host_audit.raw(meta["jobs"]))
    require(plans["order"] == list(CASES))
    facts, verified = {}, {}
    for name in CASES:
        facts[name], verified[name] = host_audit.inspect_slot(
            folder/"slots"/name, plans["jobs"], results, name)
    checks = {}
    for l, r, expect in (("first", "second", "different_estimates"),
                         ("second", "first", "different_estimates"),
                         ("first", "distant", "same_local_estimate"),
                         ("first", "first", "same_local_estimate"),
                         *((v, "first", "unknown") for v in ("current", "skip", "wrong_current", "stale_scope"))):
        t = perf_counter()
        verdict = compare(verified[l], verified[r])
        dt = perf_counter()-t
        require(verdict["status"] == expect and verdict["writes"] == 0 and not verdict["trial_authorized"])
        checks[l+"+"+r] = dict(verdict=verdict, seconds=dt)
    positive = checks["first+second"]["verdict"]["effect"]
    same = checks["first+distant"]["verdict"]["effect"]
    for v in (positive, same):
        require(v["identical_stations"] and v["identical_station_projections"] and not v["same_target_source"])
    require(positive["above_scale_mm2"] > 0 and not same["different_faces"])
    require(positive["peak_difference_upper_mm"] ==
            checks["second+first"]["verdict"]["effect"]["peak_difference_upper_mm"])
    return facts, checks


def run(folder, output):
    facts, checks = audit(folder)
    output.mkdir(exist_ok=False)
    evidence = save(output/"COMPARISON.json", dict(facts=facts, checks=checks))
    witness = checks["first+second"]["verdict"]["effect"]["witness"]
    current = load(folder/"plans"/"current.json")
    plans = {}
    for name in ("current", "target", "low"):
        source = pin(folder/"plans"/("source_"+name)/"CURRENT.json")
        plans[name] = save(output/(name+".json"), dict(evidence=evidence, source=source,
                          pixel=witness["origin_xy_px"], face=witness["face"], kind=name,
                          **{k: current[k] for k in ("kit", "kit_sha256", "installation", "blender", "region")}))
    lock = save(output/"LOCK.json", dict(plans=plans, compare=evidence, input_run=pin(folder/"RUN.json"),
                scripts={k: pin(HERE/k) for k in ("contrast.py", "compare_estimates.py", "follow.py")}))
    print(json.dumps(lock))


if __name__ == "__main__":
    run(*(Path(arg).resolve() for arg in sys.argv[1:]))
