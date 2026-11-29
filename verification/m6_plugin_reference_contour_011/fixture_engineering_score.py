"""Reconcile independently reopened candidate engineering files with sealed truth."""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter_ns
import traceback

from fixture_prepare import ROOT, pin, read, save
from fixture_score import checked, score


def run(generation, scoring):
    start = perf_counter_ns()
    base = ROOT.parent/"engineering"
    frozen = ROOT/generation/"private/TRUTH.json"
    truth = read(frozen)
    out = base/scoring
    out.mkdir(exist_ok=False)
    results = {}
    for version in ("original_001", "optimized_001"):
        result = base/version/"RESULT.json"
        delivery = read(result)
        results[version] = dict(native_archive=pin(result), cases=[])
        dest = out/version
        dest.mkdir()
        for case_ref in delivery["slots"]:
            begin = perf_counter_ns()
            case_path = checked(case_ref)
            record = read(case_path)
            key = record["case"]
            try:
                a = checked(record["live"]["analysis"])
                assert read(a)["status"] == record["status"]
                after = record.get("after")
                before = record.get("before")
                if after is not None and before is not None:
                    assert before["status"]==after["status"]=="independently_reopened"
                    assert before["input"]==record["input"]
                    assert after["input"]==record["live"]["saved"]
                    assert checked(after["geometry"]).with_suffix(".json")==checked(after["source_metadata"])
                    npz = checked(after["geometry"])
                    before_png, after_png = checked(before["front"]), checked(after["front"])
                else:
                    assert record["live"]["edit"] is None and truth["slots"][key]["occlusion"]
                    before_png = checked(truth["slots"][key]["fixture_png"])
                    npz = after_png = None
                assessment = score(frozen,key,before_png,after_png,npz,a)
                assessment.update(case=case_ref, runtime_version=version, before_frozen_render_only=before is None,
                                  analysis=pin(a), elapsed_ns=perf_counter_ns()-begin)
            except Exception:
                assessment=dict(score="driver_error", case=case_ref, failure=traceback.format_exc())
            location = save(dest/(key+".json"),assessment)
            results[version]["cases"].append(dict(id=key,status=assessment["score"],receipt=location,
                reduction=assessment.get("reduction_fraction"),
                region_coverage=(assessment.get("region_located") or {}).get("coverage_fraction"),
                correction_state=assessment.get("reported"), required_state=assessment.get("expected")))
            print(version,key,assessment["score"],assessment.get("reduction_fraction"),flush=True)
    states=[r["status"] for v in results.values() for r in v["cases"]]
    return save(out/"RESULT.json",dict(status="pass" if all(v=="pass" for v in states) else "fail", slots=len(states),
        pass_slots=states.count("pass"), truth=pin(frozen), versions=results, wall_ns=perf_counter_ns()-start))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation",choices=("gen_002",))
    parser.add_argument("--out",choices=("scoring_001","scoring_002"),default="scoring_001")
    args=parser.parse_args()
    print(run(args.generation,args.out))
