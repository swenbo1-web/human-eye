"""Score a completed 013 engineering archive without reading implementation state."""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
import traceback

import numpy as np

from fixture_freeze import HOLDOUT, ROOT, read, save, pin
from fixture_score import checked, classify, locate
from fixture_score_stage import STAGES as PRIOR_STAGES, directory_rows, phase_score
from fixture_truth import rgba

LOCK = ROOT/"freeze/private/SCORING.json"


def source_digest(native, matrix):
    h=sha256()
    for key in ("local","triangles","polygon_ids"):
        h.update(np.ascontiguousarray(native[key]).tobytes())
    h.update(np.asarray(matrix,dtype=np.float64).tobytes())
    return h.hexdigest()


def readonly_score(path, truth, slot, expected_input, expected_reference):
    case = read(path)
    live = case.get("live") or {}
    analysis_ref = live.get("analysis")
    if analysis_ref is None:
        return dict(score="fail",reason="no_native_observation_return",actual_status=case.get("status"))
    assert expected_input["sha256"] == pin(checked(case["input"]))["sha256"]
    result = read(checked(analysis_ref))
    assert result["status"] == case["status"]
    actual = classify(case["status"])
    expected = "unresolved" if slot["occlusion"] else ("repair" if slot["changed"] else "retain")
    source = read(checked(slot["fixture_facts"]))
    camera = source["camera"]
    body = next(row for row in source["objects"] if row["name"]==truth["character"])
    alpha = np.ascontiguousarray(rgba(expected_reference)[...,3]>=128)
    before = dict(np.load(checked(slot["fixture_native"])))
    same_source = (result.get("source_sha256")==source_digest(before,body["matrix"])
                   and result.get("mesh")==truth["character"] and bool(result.get("source_uid")))
    same_ref = result.get("reference_alpha_sha256")==sha256(alpha.tobytes()).hexdigest()
    metrics = result.get("metrics") or {}
    view = metrics.get("view") or {}
    same_view = (view.get("camera_world")==camera["matrix_world"]
                 and [view.get("width"),view.get("height")]==camera["resolution"])
    positive = [metrics.get(side,{}) for side in ("image_left","image_right")]
    quality = all(side.get("requested",0)>0 and side.get("subject_hits",-1)>=.8*side["requested"] for side in positive)
    detail = dict(expected=expected,observed=actual,source_verified=same_source,reference_alpha_verified=same_ref,
                  camera_verified=same_view,visibility=positive,readonly_before_proposal=True,observation=analysis_ref,
                  all_expanded_counts={k:metrics[k] for k in ("scene_objects","expanded_vertices","expanded_triangles",
                                                            "scene_rays","full_scene_renders") if k in metrics})
    gate = all((expected==actual,same_source,same_ref,same_view))
    if expected=="repair":
        focus = result.get("focus") or {}
        with np.load(checked(truth["domain"])) as domain:
            localized = locate(focus,truth,before,domain["permitted"])
        side = truth["plotting_side_column"]
        matches_side = focus.get("side")==("image_left","image_right")[side]
        matches_direction = focus.get("direction")==("toward_image_right","toward_image_left")[side]
        detail.update(located=localized,correct_side=matches_side,correct_inward_correction_direction=matches_direction)
        gate &= all((matches_side,matches_direction,localized["status"]=="pass",quality))
    elif expected=="retain":
        detail["visible_both_shoulders"] = quality
        gate &= quality and not result.get("focus")
    else:
        side = truth["plotting_side_column"]
        rows = positive[side].get("other_or_missing_rows") or []
        intersect = sorted(set(rows)&set(truth["visible_deviation_rows"]))
        bound_unknown = result.get("reason")=="current_shoulder_outline_occluded_or_unbound" and bool(intersect)
        detail.update(occlusion_rechecked_against_real_front_slab=bound_unknown,observed_occluded_deviation_rows=len(intersect))
        gate &= bound_unknown and not result.get("focus") and not live.get("saved") and not live.get("edit")
    detail.update(score="pass" if gate else "fail")
    return detail


def run(stage,mode,generation):
    if mode=="read" and stage!="holdout":
        raise ValueError("Read-only qualification uses the locked held-out suite.")
    locked=read(LOCK)
    physical=checked(locked["physical_truth"][stage])
    if physical!=PRIOR_STAGES[stage][0].resolve():
        raise ValueError("Wrong independently sealed physical truth")
    manifest=HOLDOUT if stage=="holdout" else PRIOR_STAGES[stage][1]
    manifest_data=read(manifest)
    slab=directory_rows(manifest_data)
    public_reference=checked(manifest_data["reference"])
    expected=read(physical)
    base=ROOT/"engineering"/stage
    archive=base/generation/"RESULT.json"
    delivery=read(archive)
    out=base/(mode+"_score")
    out.mkdir(exist_ok=False)
    rows=[]
    clock=perf_counter_ns()
    for idx,ref in enumerate(delivery["slots"]):
        began=perf_counter_ns()
        path=checked(ref)
        case=read(path)
        key=case["case"]
        assert key==tuple(slab)[idx]
        truth_slot=expected["slots"][key]
        expected_blend=slab[key]["blend"]
        try:
            if mode=="read":
                assessment=readonly_score(path,expected,truth_slot,expected_blend,public_reference)
            else:
                assessment=phase_score(path,physical,truth_slot,expected_blend)
        except Exception:
            assessment=dict(score="driver_error", details=traceback.format_exc())
        assessment.update(case=ref, stage=stage, mode=mode, elapsed_ns=perf_counter_ns()-began)
        destination=save(out/(key+".json"),assessment)
        rows.append(dict(case=key,status=assessment["score"],score=destination,source=ref,
                         quality=assessment.get("reduction_fraction"),
                         contact_summary=(case.get("live") or {}).get("contact_summary")))
        print(stage,mode,key,assessment["score"],assessment.get("reduction_fraction"),flush=True)
    summary=dict(status="pass" if len(rows)==5 and all(row["status"]=="pass" for row in rows) else "fail",
        supplied=len(rows),required=5, archive=pin(archive),truth=pin(physical), mode=mode,first_failed=next(
            (row["score"] for row in rows if row["status"]!="pass"),None),
        cases=rows, elapsed_ns=perf_counter_ns()-clock)
    return save(out/"RESULT.json",summary)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("development","holdout"))
    parser.add_argument("mode",choices=("write","read"))
    parser.add_argument("--generation",default="attempt_001")
    args=parser.parse_args()
    print(run(args.stage,args.mode,args.generation))
