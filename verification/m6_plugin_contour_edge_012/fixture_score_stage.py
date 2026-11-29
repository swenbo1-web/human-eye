"""Apply the frozen independent scorer to one completed 012 engineering stage."""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter_ns
import traceback

import numpy as np

from fixture_holdout import OLD, RAW, ROOT, pin, read, save
from fixture_score import TOPOLOGY, checked, classify, score

STAGES = {
    "development": (OLD/"private/TRUTH.json", OLD/"published/PUBLIC.json"),
    "holdout": (ROOT/"gen_001/private/TRUTH.json", ROOT/"gen_001/publication_002/PUBLIC.json"),
}


def directory_rows(manifest):
    return {row["id"]:row for row in (*manifest["slots"],manifest["visibility_case"])}


def independent_source(geometry, truth):
    with np.load(geometry) as actual,np.load(truth) as expected:
        for key in ("local","world",*TOPOLOGY):
            if not np.array_equal(actual[key],expected[key]):
                raise ValueError("Source geometry differs in " + key)


def phase_score(case_path, truth_path, slot_description, clean_pin):
    case=read(case_path)
    require=case["status"]
    actual=classify(require)
    expected="unresolved" if slot_description["occlusion"] else ("repair" if slot_description["changed"] else "retain")
    candidate_input=checked(case["input"])
    assert all(pin(candidate_input)[k]==clean_pin[k] for k in ("sha256","bytes"))
    live=case.get("live") or {}
    after,before=case.get("after"),case.get("before")
    analysis=checked(live["analysis"]) if live.get("analysis") else None
    if analysis is not None:
        assert read(analysis)["status"]==require
    if actual!=expected or analysis is None:
        return dict(score="fail", expected=expected, reported=actual, initial_candidate_status=require,
                    reason=live.get("reason","decision_or_analysis_failed"), before_saved=before is not None, after_saved=after is not None)
    if not (after and before):
        if expected!="unresolved" or live.get("edit") is not None or live.get("saved") is not None:
            return dict(score="fail", expected=expected, reported=actual, reason="required_saved_reopen_missing")
        assessment=score(truth_path,case["case"],checked(slot_description["fixture_png"]),None,None,analysis)
        return dict(**assessment, before_frozen_render_only=True, actual_input_verified=True)
    assert before["status"]==after["status"]=="independently_reopened"
    assert before["input"]==case["input"] and after["input"]==live["saved"]
    saved=checked(live["saved"])
    assert saved!=candidate_input
    analyze_process=read(case_path.parent/"analyze/PROCESS.json")
    after_process=read(case_path.parent/"saved_readback/PROCESS.json")
    if analyze_process["pid"]==after_process["pid"]:
        raise ValueError("Independent reopen shares write PID.")
    native=checked(after["geometry"])
    assert checked(after["source_metadata"])==native.with_suffix(".json")
    independent_source(checked(before["geometry"]),checked(slot_description["fixture_native"]))
    outcome=score(truth_path,case["case"], checked(before["front"]), checked(after["front"]),native,analysis)
    outcome.update(before_frozen_render_only=False,actual_input_verified=True,
         owned_processes={name:pin(case_path.parent/name/"PROCESS.json") for name in ("analyze","current_readback","saved_readback")})
    return outcome


def run(stage,generation):
    truth_path,manifest_path=STAGES[stage]
    archive=RAW/"engineering"/stage/generation/"RESULT.json"
    output=archive.parent.parent/"independent_score_001"
    output.mkdir(exist_ok=False)
    opened=perf_counter_ns()
    truth=read(truth_path)
    published=read(manifest_path)
    slots=directory_rows(published)
    delivered=read(archive)
    expected_order=list(slots)
    events=[]
    for index,case_ref in enumerate(delivered["slots"]):
        began=perf_counter_ns()
        case_path=checked(case_ref)
        row=read(case_path)
        case=row["case"]
        assert case==expected_order[index]
        try:
            result=phase_score(case_path,truth_path,truth["slots"][case],slots[case]["blend"])
        except Exception:
            result=dict(score="driver_error", details=traceback.format_exc())
        result.update(case=case_ref, case_id=case, scored_elapsed_ns=perf_counter_ns()-began)
        dest=save(output/(case+".json"),result)
        events.append(dict(id=case,score=result["score"], expected=result.get("expected"),
                     reported=result.get("reported"), reduction=result.get("reduction_fraction"),
                     off_domain=len(result.get("geometry",{}).get("off_domain_vertices",[])),
                     coverage=(result.get("region_located") or {}).get("coverage_fraction"), receipt=dest))
        print(stage,case,result["score"], result.get("reduction_fraction"), events[-1]["off_domain"], flush=True)
    qualified=sum(row["score"]=="pass" for row in events)
    first=next((row["receipt"] for row in events if row["score"]!="pass"),None)
    if len(events)!=5 and first is None:
        first=pin(archive)
    return save(output/"RESULT.json",dict(status="pass" if qualified==len(events)==5 else "fail", supplied=len(events),
                required=5, pass_slots=qualified, first_failure=first, cases=events, archive=pin(archive),
                manifest=pin(manifest_path), truth=pin(truth_path), wall_ns=perf_counter_ns()-opened))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=tuple(STAGES))
    parser.add_argument("--generation",choices=("attempt_001",),default="attempt_001")
    args=parser.parse_args()
    print(run(args.stage,args.generation))
