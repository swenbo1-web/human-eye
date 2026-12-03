"""Independently bind actual ordinary receipts to frozen native and optical arithmetic."""

from math import fsum
from time import perf_counter_ns

import numpy as np

from numerical062 import NEW, OLD, FROZEN, ARRIVAL_MM, NATIVE_EPSILON_MM
from numerical062 import brush, checked, dump, must, optical_interval, pin, ray_hit, read


def native(path):
    with np.load(path,allow_pickle=False) as data:
        return {k:data[k] for k in ("world","local","triangles","matrix")}


def match(a,b):
    return all(np.array_equal(a[k],b[k]) for k in a)


def close(a,b,atol=2e-9):
    return bool(np.allclose(a,b,rtol=0.,atol=atol))


def actual(generation):
    root=NEW/"ordinary"/generation
    leaf=root/"A"
    summary=read(root/"RESULT.json")
    stage=read(leaf/"STAGE.json")
    response=read(leaf/"EXPLICIT_PRESTROKE.json")
    body=response["body"]
    check=body["prestroke_check"]
    before_path=leaf/"NATIVE_BEFORE.npz"
    before=native(before_path)
    must(summary["status"]=="pass" and stage["opt_in"]==body and not response["is_error"]
         and not body["wrote_shape_key"] and check["trial_attempts_remaining"]==1
         and check["arrival_tolerance_mm"]==ARRIVAL_MM and check["coordinate_uncertainty_mm"]==NATIVE_EPSILON_MM
         and check["healthy_ideal_depth"]["status"]=="unknown"
         and match(before,native(checked(stage["exact_after_reads"]))),"Actual ordinary readonly custody failed")
    return leaf,stage,body,check,before,{"receipt":pin(leaf/"EXPLICIT_PRESTROKE.json"),
            "before":pin(before_path),"after":stage["exact_after_reads"],"native_exact_zero_for_measure":True}


def check_views(body,before,mark,proof,point):
    faces=before["triangles"]
    vertices=faces[mark["triangle"]]
    bary=np.asarray(point["barycentric"])
    bary/=bary.sum()
    bary[-1]=1.-bary[0]-bary[1]
    must(vertices.tolist()==mark["vertices"] and close(mark["barycentric"],bary,1e-13),"Raw marker changed native source")
    world=bary@before["world"][vertices]
    axis=np.asarray(proof["view_direction_outward"],dtype=float)
    axis/=np.linalg.norm(axis)*1000.*proof["units_m"]
    evidence=next(row for row in body["target_evidence"]["points"] if row["triangle"]==mark["triangle"])
    measurements={}
    for role in ("front","target_angle"):
        cam=body["target_evidence"]["cameras"][role]
        expected=optical_interval(world,point["target_pixels"][role],axis,cam)
        archived_named_skin=ray_hit(before["world"],faces,cam,world)
        must(archived_named_skin["first_source_triangle"]==mark["triangle"]
             and archived_named_skin["deviation_from_registered_mm"]<=NATIVE_EPSILON_MM,"Wrong named-skin first face")
        view=evidence["views"][role]
        must(close(expected["pixels_per_mm"],view["rate_px_per_mm"])
             and expected["target_crop_xy"]==view["goal_crop_xy"],"Actual image transform or mark differs")
        if view["native_source_ray"]=="same_open_triangle":
            must(close(expected["current_crop_xy"],view["current_crop_xy"]), "Actual native material projection differs")
        else:
            must("current_crop_xy" not in view,"Current projection presented as measured for blocked point")
        measurements[role]={**expected,"ray_result":view["native_source_ray"],**archived_named_skin}
    return measurements


def verify_yanyite(generation,blocked_marker=None):
    reference=read(NEW/"geometry/PUBLIC_YANYITE_002.json")
    leaf,stage,body,check,before,evidence=actual(generation)
    must(match(before,native(checked(reference["source"]))),"Actual candidate Yanyite differs from original native source")
    expected=read(FROZEN/"INPUTS.json")
    proof=read(checked(expected["registration"]))
    inputs=read(checked(expected["sparse_targets"]))["guides"][0]["points"]
    must(close(check["peak_displacement_cap_mm"],reference["brush"]["original_peak_mm"])
         and close(check["total_displacement_cap_mm"],reference["brush"]["original_total_mm"])
         and check["per_point_bounds_spend_same_budget_independently"]
         and len(check["marks"])==len(inputs)==3 and "preview" not in stage
         and "strength_feasibility" not in body,"Yanyite gained a write operation or a different allowance")
    expected_decision="needs_source_visibility_evidence" if blocked_marker else "unsupported_by_original_stroke"
    must(check["decision"]==expected_decision,"Wrong actual pre-stroke recommendation")
    evidence["decision"]=expected_decision
    evidence["marks"]=[]
    for mark,point,truth in zip(check["marks"],inputs,reference["marks"],strict=True):
        row=mark["triangle"]
        must(row==truth["source_triangle"] and sorted(mark["write_support"]["fixed_vertices"])==sorted(truth["fixed_corners"])
             and not mark["write_support"]["full_triangle_supported"],"Native fixed support mismatch")
        views=check_views(body,before,mark,proof,point)
        one={"row":row,"views":views,"result":mark}
        if row==blocked_marker:
            must(mark["visibility"]=={"status":"unknown","view_issues":{"front":"foreground_first_hit"}}
                 and not any(k in mark for k in ("authored_outward_interval_mm","actual_outward_since_bind_mm","relaxed_reach")),
                 "Foreground received an unsupported displacement or interval")
        else:
            bounds=mark["relaxed_reach"]
            impossible=truth["criteria"]["arrival_tolerance_not_reached_by_any_allowed_stroke_proved"]
            must(mark["visibility"]["status"]=="verified" and mark["actual_outward_since_bind_mm"]==0.
                 and close(mark["authored_outward_interval_mm"],truth["common_target_interval_mm"])
                 and close(bounds["optimistic_raw_upper_mm"],truth["relaxed_upper_mm"],1e-12)
                 and close(bounds["conservative_upper_mm"],truth["rounding_widened_upper_mm"],1e-12)
                 and bounds["nominal_interval"]==bounds["whole_interval_within_tolerance"]=="ruled_out"
                 and (bounds["any_target_within_tolerance"]=="ruled_out")==impossible,
                 "Actual Yanyite authored interval, attainable bound or arrival verdict differs")
        evidence["marks"].append(one)
    if blocked_marker:
        file=leaf/"PHYSICAL_FOREGROUND.json"
        raw=read(file)
        baseline,occluded=raw["first_hit_before"],raw["first_hit_with_foreground"]
        sparse_ray=occluded[str(blocked_marker)]["front"]
        pairs=[(marker,view) for marker in baseline if marker!="binding_ray" for view in baseline[marker]
               if baseline[marker][view]!=occluded[marker][view]]
        gap=np.linalg.norm(np.asarray(baseline[str(blocked_marker)]["front"]["point"])-sparse_ray["point"])*1000.
        must(raw["status"]=="pass" and baseline["binding_ray"]==occluded["binding_ray"]
             and pairs==[(str(blocked_marker),"front")] and sparse_ray["object"]==raw["disposable_test_object"]
             and close(gap,raw["displacement_mm"],.002),"Physical one-ray control not reproducible")
        evidence.update(physical_foreground=pin(file),actual_foreground_lead_mm=float(gap),changed_ray_count=len(pairs))
    return evidence


def verify_yunhex():
    truth=read(NEW/"geometry/HISTORICAL_YUNHEX_001.json")
    leaf,stage,body,check,before,evidence=actual("b_yunhex_001")
    layout=read(checked(truth["input_contract"]))
    proof=read(checked(layout["registration"]))
    points=read(checked(layout["sparse_targets"]))["guides"][0]["points"]
    must(match(before,native(checked(truth["fresh_source_native"]))) and check["decision"]=="original_native_forecast_calculable",
         "The candidate no longer resolves the positive against its original native source")
    option,=body["strength_feasibility"]["options"]
    preview=native(checked(stage["native_trial"]))
    rolled_back=native(checked(stage["after_revert"]))
    must(match(rolled_back,before) and match(preview,native(checked(truth["historical_cold_native"])))
         and stage["preview"]["shape_key_coordinate_sha256"]==option["projected_shape_key_coordinate_sha256"],
         "Actual positive forecast-to-preview canonical coordinates or full revert differ")
    active,_,protected=brush(before["world"],before["triangles"],proof)
    delta=(preview["world"]-before["world"])*(1000*proof["units_m"])
    moving=set(np.flatnonzero(np.any(delta!=0,axis=1)))
    magnitude=np.linalg.norm(delta,axis=1)
    must(moving<=set(active) and not moving&protected and len(moving)==truth["exact_moving_vertices"]
         and close(fsum(magnitude),truth["exact_total_mm"],1e-12) and close(max(magnitude),truth["exact_peak_mm"],1e-12),
         "Actual positive touched hard or unsupported coordinates")
    measurements=[]
    for mark,point,actual_mark,control in zip(check["marks"],points,option["markers"],truth["markers"],strict=True):
        row=mark["triangle"]
        must(row==control["source_triangle"]==actual_mark["triangle"] and mark["actual_outward_since_bind_mm"]==0.
             and mark["visibility"]["status"]=="verified" and mark["write_support"]["full_triangle_supported"]
             and close(mark["authored_outward_interval_mm"],control["common_target_interval_mm"])
             and close(actual_mark["axial_change_mm"],control["historical_cold_native_axial_mm"],1e-12)
             and close(actual_mark["remaining_target_interval_mm"],control["historical_remaining_interval_mm"])
             and not actual_mark["target_interval_within_arrival_tolerance"],"Positive measurement or whole interval guarantee changed")
        measurements.append({"row":row,"views":check_views(body,before,mark,proof,point),"actual_forecast":actual_mark})
    evidence.update(decision=check["decision"],exact_trial=stage["native_trial"],exact_rollback=stage["after_revert"],
                    same_historical_cold_native=True,exact_moving_vertices=len(moving),hard_motion_mm=0.,
                    actual_total_motion_mm=fsum(magnitude),markers=measurements)
    return evidence


if __name__=="__main__":
    start=perf_counter_ns()
    evidence={"yanyite_clear":verify_yanyite("b_yanyite_001"),
              "yanyite_noncenter_foreground":verify_yanyite("b_yanyite_occluded_001",37849),
              "yunhex_true_preview_and_exact_rollback":verify_yunhex()}
    dump(NEW/"geometry/ACTUAL_NUMERIC_001.json",{"status":"pass","cases":evidence,"elapsed_ns":perf_counter_ns()-start})
