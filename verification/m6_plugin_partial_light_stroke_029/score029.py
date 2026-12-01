"""Reopen a selected 029 half stroke and compare the same planned dose."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np

from run029 import ROOT, need, now, pin, read, put
from truth026 import compare, details, statistics

RUNS=ROOT.parent
PRIOR26=RUNS/"M6-PLUGIN-SPARSE-REFINE-TARGET-026"
PRIOR27=RUNS/"M6-PLUGIN-JOINT-REFINE-TARGET-027"


def private(case):
    if case=="holdout":
        return PRIOR26/"fixture_026a/truth_private/holdout/PRIVATE.json"
    return PRIOR27/"scoring/new_config/NEW_CONFIG_PRIVATE_SCORING.json"


def decoded(pin0):
    src=Path(pin0["path"])
    need(pin(src)==pin0,"Frozen coordinate packet mismatches")
    with np.load(src,allow_pickle=False) as data:
        return dict(data)


def mark_sample(rows, direction, source, actual):
    rows_out=[]
    for marker in rows:
        indices=marker["native_vertices"]
        bary=np.asarray(marker["barycentric"])
        vector=bary @ (actual[indices]-source[indices])
        axial=float(vector @ direction)
        rows_out.append({"triangle":marker["triangle"],"axial_step_mm":axial,
                         "lateral_step_mm":float(np.linalg.norm(vector-axial*direction))})
    return rows_out


def score(case, stage, receipt, output):
    t0=now()
    output.mkdir(parents=True,exist_ok=False)
    facts=read(stage)
    preview=facts["preview"]
    proposal=preview["surface_estimate"]
    value=proposal["half_stroke"]
    intended=np.asarray(value["partial_step_target_axial_mm"])
    compare(private(case),receipt,output/"native")
    observed=read(output/"native/INDEPENDENT_SCORE.json")
    evidence=read(private(case))
    fixture=decoded(evidence["native_before"]["arrays"])
    new=decoded(observed["independent_reopen"]["arrays"])
    proof=details(evidence["native_before"])
    registration=proof["registration"]
    mm=registration["units_m"]*1000
    direction=np.asarray(registration["view_direction_outward"])
    direction=direction/np.linalg.norm(direction)
    healthy=decoded(evidence["score_truth"])
    groups=decoded(observed["pointwise_arrays"])
    marks=evidence["valid_target_intent"]["points"]
    support=fixture["weights"]
    planned=proposal["estimated_total_displacement_mm"]
    strength=planned/float(support.sum())
    matrix=fixture["matrix"]
    unchanged_world=fixture["world"]
    fixed_world=(fixture["local"].astype(np.float64)+(support*strength)[:,None]*direction @
                 np.linalg.inv(matrix[:3,:3]).T/mm).astype(np.float32) @ matrix[:3,:3].T + matrix[:3,3]
    fixed_changes=(fixed_world-unchanged_world)*mm
    fixed_remaining=(healthy["world"]-fixed_world)*mm
    fixed_signed=fixed_remaining @ direction
    fixed_lateral=np.linalg.norm(fixed_remaining-fixed_signed[:,None]*direction,axis=1)
    fixed_marks=mark_sample(marks,direction,unchanged_world*mm,fixed_world*mm)
    unmarked=groups["unmarked_comparable_brush_vertices"]
    fixed_zone=statistics(unmarked,fixed_signed,fixed_lateral,np.linalg.norm(fixed_changes,axis=1),groups["area_mm2"])
    m=observed["movement"]
    independent=np.asarray([x["actual_step_mm"] for x in observed["sparse_points"]])
    computed=mark_sample(marks,direction,unchanged_world*mm,new["world"]*mm)
    registration_intervals=[x["interval_mm"] for x in facts["candidate_prediction"]["target_evidence"]["points"]]
    end_intervals=[[lo-v,hi-v] for (lo,hi),v in zip(registration_intervals,independent,strict=True)]
    original_limits=np.asarray(value["original_conservative_axial_mm"])
    typed=lambda a:sha256(repr((a.dtype.str,a.shape)).encode("ascii")+a.tobytes()).hexdigest()
    forecast=facts["candidate_prediction"]["strength_feasibility"]["half_light"]
    strict=(len(independent)==2 and min(independent)>.003 and np.max(np.abs(independent-intended))<=.002
            and all(independent<=original_limits) and max(x["lateral_step_mm"] for x in computed)<=.003
            and m["maximum_mm"]<=.68 and m["total_mm"]<=forecast.get("total_displacement_cap_mm",float("inf"))
            and m["native_maximum_edge_slope"]<=.55 and not m["protected_or_outside_changed"]
            and observed["end"]["entire_known_normal"]["moved_3um_vertices"]==0
            and typed(new["local"])==forecast["projected_evaluated_coordinates_sha256"])
    record={"case":case,"status":"pass" if strict else "fail","independent":pin(output/"native/INDEPENDENT_SCORE.json"),
            "baseline_native":evidence["native_before"]["arrays"],"actual_evaluated":observed["independent_reopen"]["arrays"],
            "model_scope_unchanged":not m["protected_or_outside_changed"],
            "explicit_forecast_shape_matches_reopened":typed(new["local"])==forecast["projected_evaluated_coordinates_sha256"],
            "original_pixel_interval_mm":registration_intervals,"actual_original_residual_interval_mm":end_intervals,
            "half_target_axial_mm":intended.tolist(),"actual":computed,"movement":m,
            "unmarked_actual":observed["end"]["unmarked_comparable_brush_vertices"],
            "known_normal":observed["end"]["entire_known_normal"],
            "fixed_equal_planned_dose_counterfactual":{"planned_total_mm":planned,
                "actual_rounded_total_mm":float(np.linalg.norm(fixed_changes,axis=1).sum()),
                "fixed_markers":fixed_marks,"unmarked":fixed_zone,
                "fixed_strength_mm":strength,"Blender_write_or_contact_check":"not_run_counterfactual"},
            "forecast_budget_mm":forecast.get("total_displacement_cap_mm"),
            "elapsed_ns":now()-t0}
    put(output/"QUALITY.json",record)
    print(case,record["status"],independent.tolist(),m["total_mm"],flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument("case",choices=("holdout","new_config"))
    cli.add_argument("--leaf",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    a=cli.parse_args()
    score(a.case,a.leaf/"STAGE.json",a.leaf/"FIRST_INDEPENDENT_REOPEN.json",a.out)
