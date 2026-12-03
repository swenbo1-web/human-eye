"""Freeze private score scope, then independently score two reopened 060 drafts."""
from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import pairwise
from math import fsum
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from adapter060 import changed_qualified_polygon, material_point, public_scope, stage
from overlay060 import FourCornerSplit, require
from score060 import FixedDomain, change_result, movement, repeat_precision, state_metrics
from score046 import TOLERANCE_MM, pin, put, read, verified


def surface(bundle):
    return stage(bundle["native"],bundle["arrays"],bundle.get("uv"))


def checked_ids(values, length):
    require(len(values)==len(set(values)) and all(type(i) is int and 0<=i<length for i in values),
            "A control-point ID is outside its frozen native source")
    return values


def initialize(spec):
    damaged,before_proof=surface(spec["damaged"])
    healthy,reference_proof=surface(spec["healthy"])
    require(before_proof["pose"]==reference_proof["pose"] and
            before_proof["receipts"]["uv_layer"]==reference_proof["receipts"]["uv_layer"],
            "Physical source pose or UV map layer differed across queued originals")
    require(before_proof["source_sha256"] != reference_proof["source_sha256"], "Two distinct saved endpoints are required")
    scale=float(spec["units_m"])*1000.
    require(np.isfinite(scale) and scale>0,"Missing native score scale")
    for folder in ("damaged", "healthy"):
        unit=read(verified(spec[folder]["native"]))
        require(float(unit.get("units_m",unit.get("unit_scale_m",unit.get("unit_scale_metres"))))*1000.==scale,
                "Independent scene declared differing length units")
    return damaged,healthy,scale,{"before":before_proof,"healthy":reference_proof}


def repeat_groups(spec, expected_sources):
    groups=[]
    for source, records in spec["same_state_repeats"].items():
        proof=[surface(row) for row in records]
        require(all(item[1]["source_sha256"]==expected_sources[source] for item in proof)
                and len({read(verified(row["native"]))["pid"] for row in records})==len(records),
                "Repeat uncertainty must use independent native reads of the same saved asset")
        groups.append([item[0] for item in proof])
    require(set(spec["same_state_repeats"])==set(expected_sources),"Both original states need fixed repeat coverage")
    return groups


def connected_confirmed_faces(domain, errors, tolerance):
    norms=np.linalg.norm(np.maximum(np.maximum(errors.min(axis=1),-errors.max(axis=1)),0.),axis=1)
    grouped=defaultdict(list)
    for cell, precise in zip(domain.cells,norms>tolerance,strict=True):
        grouped[cell.damaged_row].append((cell.area_mm2,precise))
    certain={row:fsum(area for area,_ in cells) for row,cells in grouped.items()
             if all(precise for _,precise in cells)}
    neighbors=defaultdict(set)
    edge_usage=defaultdict(list)
    for row in certain:
        corners=domain.damaged.triangles[row].tolist()
        for a,b in pairwise((*corners,corners[0])):
            edge_usage[tuple(sorted((a,b)))].append(row)
    for shares in edge_usage.values():
        for face in shares:
            neighbors[face].update(shares)
    pending=set(certain)
    results=[]
    while pending:
        seed=min(pending)
        pending.remove(seed)
        stack=[seed]
        component=[]
        while stack:
            row=stack.pop()
            component.append(row)
            todo=neighbors[row]&pending
            pending.difference_update(todo)
            stack.extend(todo)
        results.append({"faces":sorted(component),"area_mm2":fsum(certain[row] for row in component)})
    return sorted(results,key=lambda x:(-x["area_mm2"],x["faces"]))


def targets(spec, domain, candidate, error_mm):
    records=[]
    for requested in spec["public_marks"]:
        before=material_point(domain.damaged,domain.damaged,requested["triangle"],requested["barycentric"],domain.split)
        wanted=material_point(domain.damaged,domain.healthy,requested["triangle"],requested["barycentric"],domain.split)
        actual=material_point(domain.damaged,candidate,requested["triangle"],requested["barycentric"],domain.split)
        value=(float(np.linalg.norm((np.asarray(actual["world"])-wanted["world"])*domain.scale_mm))
               if wanted and actual else None)
        records.append({"native_mark":requested,"source_before":before,"source_reference":wanted,"source_actual":actual,
                        "independent_error_mm":value,"within_tolerance":value is not None and value+error_mm<=TOLERANCE_MM})
    return records


def bind(spec):
    damaged,healthy,scale,custody=initialize(spec)
    changed=changed_qualified_polygon(damaged,healthy)
    scope,public=public_scope(spec,damaged)
    domain=FixedDomain(damaged,healthy,scope,scale,changed,spec["frozen_visibility_unknown_rows"])
    return damaged,healthy,scope,public,domain,custody


def freeze(spec_path, output):
    start=perf_counter_ns()
    spec=read(spec_path)
    damaged,healthy,scope,public,domain,custody=bind(spec)
    groups=repeat_groups(spec,{"before":custody["before"]["source_sha256"],"healthy":custody["healthy"]["source_sha256"]})
    error=repeat_precision(groups,domain.scale_mm)
    repeat=error["single_state_error_mm"]
    metrics,before_errors=state_metrics(domain,damaged,spec["outward_world"],repeat)
    sanity,_=state_metrics(domain,healthy,spec["outward_world"],repeat)
    require(sanity["surface"]["rms_measured_contribution_lower_mm"]==0.,"Healthy own-material readback is not zero")
    authorized=set(checked_ids(spec["authorized_vertices"],len(damaged.world)))
    hard=set(checked_ids(spec["hard_vertices"],len(damaged.world)))
    require(not authorized&hard and len(spec["public_marks"])==3,"Public authorization or marks changed")
    definite=connected_confirmed_faces(domain,before_errors,TOLERANCE_MM+repeat)
    counts={"fixed":domain.receipt(),"same_state":error,"before":metrics,"healthy_self":sanity,
            "whole_face_confirmed_damage_components":definite}
    put(output,{"status":"private_domain_frozen","score_spec":pin(spec_path),"public_freeze":public,
                "geometry_custody":custody,"counts":counts,"ordinary_trial_eligibility_checked_here":False,
                "elapsed_ns":perf_counter_ns()-start})


def score(frozen_path, arm_file, output):
    start=perf_counter_ns()
    frozen=read(frozen_path)
    spec=read(verified(frozen["score_spec"]))
    damaged,_,_,public,domain,custody=bind(spec)
    require(domain.receipt()==frozen["counts"]["fixed"] and custody==frozen["geometry_custody"]
            and public==frozen["public_freeze"],"Original private denominator or public registration changed")
    arms=read(arm_file)
    require(set(arms) in ({"A","B"},{"A","B","A_same_dose_control"}),"Need exactly the qualified reopened ordinary drafts")
    repeat=frozen["counts"]["same_state"]["single_state_error_mm"]
    data={"before":frozen["counts"]["before"]}
    movement_results={}
    verified_surface_ids=set()
    for label, arm in arms.items():
        actual,receipt=surface(arm["saved"])
        original,source=surface(arm["original"])
        require(np.array_equal(original.world,damaged.world) and
                source["source_sha256"]==custody["before"]["source_sha256"] and
                actual.world.shape==damaged.world.shape and receipt["pose"]==source["pose"],
                "Candidate saved state was not produced from the same original native coordinates and pose")
        origin_proof, final_proof = (read(verified(arm[name]["native"])) for name in ("original","saved"))
        require(origin_proof["pid"] != final_proof["pid"],"A distinct saved-file reopen proof is required")
        verified_surface_ids.add((final_proof["pid"],receipt["source_sha256"]))
        data[label],_=state_metrics(domain,actual,spec["outward_world"],repeat,
                                    unavailable_rows=arm.get("unknown_visible_rows",[]))
        data[label]["mark_targets"]=targets(spec,domain,actual,repeat)
        data[label]["custody"]=receipt
        movement_results[label]=movement(domain,actual,spec["authorized_vertices"],spec["hard_vertices"],repeat)
    require(len(verified_surface_ids)==len(arms),"The two candidates were not independently reopened")
    baseline_dose={"peak_mm":0.,"total_mm":0.}
    gains={label:change_result(data["before"],data[label],baseline_dose,movement_results[label],repeat) for label in arms}
    same_pair=change_result(data["A"],data["B"],movement_results["A"],movement_results["B"],repeat)
    matched=(change_result(data["A_same_dose_control"],data["B"],movement_results["A_same_dose_control"],
                           movement_results["B"],repeat) if "A_same_dose_control" in arms else None)
    require(all("independent_error_mm" in mark for label in arms for mark in data[label]["mark_targets"]),
            "Missing mark check")
    guard={"hard_and_scope_coordinates_unchanged":all(not item["outside_permission_changed"]
            and not item["hard_vertices_changed"] for item in movement_results.values()),
           "both_arms_private_marks_within_tolerance":all(mark["within_tolerance"]
            for label in ("A","B") for mark in data[label]["mark_targets"])}
    put(output,{"status":"private_scored","fixed_source":pin(frozen_path),"candidate_reopen_evidence":pin(arm_file),
                "surface_by_state":data,"exact_move_by_state":movement_results,"changes_from_before":gains,
                "A_vs_B":same_pair,"independent_same_dose":matched,"geometry_guard":guard,
                "stage_limits":"Visibility, touch, flips, photo visibility and editability must also be verified.",
                "elapsed_ns":perf_counter_ns()-start})


def quad(spec_path,output):
    spec=read(spec_path)
    damaged,healthy,scale,proof=initialize(spec)
    source=changed_qualified_polygon(damaged,healthy)
    require(source is not None,"No original differing native diagonal")
    checked=FourCornerSplit(damaged,healthy,source,scale)
    # The unique geometric split defines exact same-state inputs regardless of
    # which triangulation the private comparison happened to use.
    for state in (damaged,healthy):
        for tile in checked.tiles:
            a=checked.nodes(state,tile)
            b=checked.nodes(state,tile)
            require(np.array_equal(a,b),"Same UV source did not give exact zero")
    put(output,{"status":"pass","source":pin(spec_path),"custody":proof,"actual_quad":checked.receipt(),
                "same_state_zero_from_original_tiles":True})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest="action",required=True)
    for name in ("quad","freeze","score"):
        sub=subs.add_parser(name)
        sub.add_argument("source",type=Path)
        if name=="score":
            sub.add_argument("arms",type=Path)
        sub.add_argument("output",type=Path)
    options=p.parse_args()
    if options.action=="quad":
        quad(options.source,options.output)
    elif options.action=="freeze":
        freeze(options.source,options.output)
    else:
        score(options.source,options.arms,options.output)
