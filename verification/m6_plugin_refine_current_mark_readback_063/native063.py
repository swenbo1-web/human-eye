"""Private native scoring of 063 Yunhex drafts, using public registered design inputs."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_prestroke_target_check_062"))
from numerical062 import (ARRIVAL_MM, NATIVE_EPSILON_MM, RUNS, brush, checked, dump, must,
                          optical_interval, pin, ray_hit, read)


ROOT=RUNS/"M6-PLUGIN-REFINE-CURRENT-MARK-READBACK-063"
LIGHT=RUNS/"M6-PLUGIN-PARTIAL-LIGHT-STROKE-029"
MODERATE=RUNS/"M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062"
REGISTRY=LIGHT/"intake/holdout.json"
PINNED_SOURCE="7a289d56fb24fd61890619ba7da97fc21bfda266cd54d0b4b3e2c36903b289bf"
ARRAYS=("world","local","triangles","matrix")
GEOMETRY_FIELD="evaluated_geometry_sha256"
BASE_FIELD="base_geometry_sha256"


def loaded(path):
    path=checked(path) if isinstance(path,dict) else path
    with np.load(path,allow_pickle=False) as data:
        return {k:data[k] for k in data.files}


def same(a,b,keys=ARRAYS):
    return all(np.array_equal(a[k],b[k]) for k in keys)


def near(a,b,atol=2e-9):
    return bool(np.allclose(a,b,rtol=0.,atol=atol))


def approved():
    source=read(REGISTRY)
    common=read(RUNS/"M6-PLUGIN-JOINT-REFINE-TARGET-027"/"intake/holdout.json")
    for key in ("asset","registration","visual","sparse_targets","current_only"):
        must(source[key]==common[key],"Historical actions did not use the same asset and authority")
        checked(source[key])
    must(source["asset"]["sha256"]==PINNED_SOURCE and source["base_geometry_sha256"]==common["base_geometry_sha256"],
         "Unexpected ordinary source or base shape")
    proof=read(checked(source["registration"]))
    points=read(checked(source["sparse_targets"]))["guides"][0]
    must(points["target_id"]==source["target_id"]==common["target_id"],"Wrong author-supplied target set")
    return source,proof,points["points"]


def measure_state(before,active,proof,points,cams):
    must(same(before,active,("triangles","matrix")),"Pose, source or triangle registration changed")
    scale=proof["units_m"]*1000.
    outward=np.asarray(proof["view_direction_outward"],dtype=float)
    outward/=np.linalg.norm(outward)
    active_support,boundary,protected=brush(before["world"],before["triangles"],proof)
    authorized=set(proof["transition_vertices"])
    changed={int(v) for v in np.flatnonzero(np.any(active["local"]!=before["local"],axis=1))}
    moved_native={int(v) for v in np.flatnonzero(np.any(active["world"]!=before["world"],axis=1))}
    must(changed==moved_native and changed<=set(active_support) and not changed&protected,
         "Original permission, boundary support or protected coordinates changed")
    delta=(active["world"]-before["world"])*scale
    magnitude=np.linalg.norm(delta,axis=1)
    measurements=[]
    for spec in points:
        triangle=spec["triangle"]
        ids=before["triangles"][triangle]
        bary=np.asarray(spec["barycentric"],dtype=float)
        bary/=bary.sum()
        bary[-1]=1.-bary[0]-bary[1]
        original=bary@before["world"][ids]
        current=bary@active["world"][ids]
        move=bary@delta[ids]
        measured=float(move@outward)
        views={}
        for name in ("front","target_angle"):
            camera=cams[name]
            optical=optical_interval(original,spec["target_pixels"][name],outward/scale,camera)
            hit=ray_hit(active["world"],active["triangles"],camera,current)
            must(hit["first_source_triangle"]==triangle and hit["deviation_from_registered_mm"]<=NATIVE_EPSILON_MM,
                 "Independent moved mesh first source ray missed the registered material point")
            views[name]={**optical,**hit}
        lower=float(max(v["interval_mm"][0] for v in views.values() if v["interval_mm"][0] is not None))
        upper=float(min(v["interval_mm"][1] for v in views.values() if v["interval_mm"][1] is not None))
        remaining=[lower-measured,upper-measured]
        measurements.append({"triangle":triangle,"vertices":ids.tolist(),"barycentric":bary.tolist(),
                             "original_world":original.tolist(),"actual_world":current.tolist(),"views":views,
                             "actual_outward_since_bind_mm":measured,
                             "actual_lateral_since_bind_mm":float(np.linalg.norm(move-measured*outward)),
                             "authored_outward_interval_mm":[lower,upper],
                             "actual_remaining_to_authored_interval_mm":remaining,
                             "lower_endpoint_within_arrival_tolerance":abs(remaining[0])<=ARRIVAL_MM,
                             "whole_interval_within_arrival_tolerance":max(map(abs,remaining))<=ARRIVAL_MM})
    return {"native_vertex_count":len(active["world"]),"original_positive_brush_count":len(active_support),
            "moved_original_controls":sorted(changed),"hard_touched":len(changed&protected),
            "outside_registered_touched":len(changed-authorized),"on_original_boundary_touched":len(changed&set(boundary)),
            "total_control_displacement_mm":float(magnitude.sum()),"peak_control_displacement_mm":float(magnitude.max()),
            "marks":measurements}


def crosscheck(body, expected):
    pack=body["current_mark_readback"]
    must(pack[BASE_FIELD]==body[BASE_FIELD] and pack[GEOMETRY_FIELD]==body[GEOMETRY_FIELD]
         and pack["scope_ref"]==body["scope_ref"] and pack["preview_ref"]==body["preview_ref"],
         "Envelope relabelled native source, scope or live draft")
    keys=("actual_outward_since_bind_mm","actual_lateral_since_bind_mm","authored_outward_interval_mm",
          "actual_remaining_to_authored_interval_mm")
    for row,truth in zip(pack["marks"],expected["marks"],strict=True):
        must(row["triangle"]==truth["triangle"] and row["vertices"]==truth["vertices"]
             and near(row["barycentric"],truth["barycentric"],1e-13)
             and row["visibility"]["status"]=="verified"
             and all(near(row[k],truth[k]) for k in keys)
             and all(row[k]==truth[k] for k in ("lower_endpoint_within_arrival_tolerance","whole_interval_within_arrival_tolerance")),
             "Actual ordinary packet's measured material point or arrival state differs from native coordinates")
    return {"match":True,"bound":{k:pack[k] for k in (BASE_FIELD,GEOMETRY_FIELD,"scope_ref","preview_ref")}}


def archive(output):
    started=perf_counter_ns()
    source,proof,points=approved()
    half=LIGHT/"model_scoring/s01"
    saved_light=half/"PRODUCT_REOPEN.json"
    half_release=read(saved_light)
    half_native=half/"post_native/new_readback/NATIVE.npz"
    half_metadata=read(half_native.with_suffix(".json"))
    half_engineering=LIGHT/"engineering/live_002/holdout"
    half_original_write=half_engineering/"EXPLICIT_HALF_PREVIEW.json"
    half_check=read(half_original_write)
    half_read=half_engineering/"MEASURE_SELECTED.json"
    half_body=read(half_read)["body"]
    half_file=pin(half_release["save_receipt"]["path"])
    must(half_release["status"]=="verified" and half_metadata["source_sha256"]==half_release["saved_file"]["sha256"]==half_file["sha256"]
         and len({half_metadata["pid"],half_release["verification"]["readback"]["pid"],half_release["save_receipt"]["saved_host_pid"]})==3
         and half_check["args"]["stroke_mode"]=="half" and half_check["args"]["strength"]=="light"
         and half_check["body"][GEOMETRY_FIELD]==half_body[GEOMETRY_FIELD]==half_release["save_receipt"][GEOMETRY_FIELD],
         "Original authorized half stroke and independently reopened saved share no exact identity")
    stage=MODERATE/"ordinary/b_yunhex_001/A"
    b_source=stage/"NATIVE_BEFORE.npz"
    before=loaded(b_source)
    b_preview=stage/"NATIVE_ACTUAL_QUALIFIED_PREVIEW.npz"
    b_base=stage/"EXPLICIT_PRESTROKE.json"
    b_body=read(b_base)["body"]
    b_original_write=stage/"TRUE_QUALIFIED_TRIAL.json"
    b_write=read(b_original_write)
    b_closed=read(MODERATE/"geometry/HISTORICAL_YUNHEX_001.json")
    moderate=loaded(b_preview)
    moderate_cold=loaded(b_closed["historical_cold_native"])
    light=loaded(half_native)
    must(b_write["arguments"]["strength"]=="moderate" and same(moderate,moderate_cold)
         and same(moderate_cold,light,("triangles","matrix","loops","polygons")) and not same(moderate,light),
         "Two levels are not comparable or were not physically distinct")
    targets=half_body["target_evidence"]
    other=b_body["target_evidence"]
    camera=targets["cameras"]
    must(camera==other["cameras"] and targets["camera_registration_sha256"]==other["camera_registration_sha256"]
         and targets["registration_sha256"]==other["registration_sha256"]
         and targets["geometry_sha256"]==other["geometry_sha256"]==source["base_geometry_sha256"],
         "Historical readbacks do not have equal camera and source bindings")
    evidence={"light_half":measure_state(before,light,proof,points,camera),
              "moderate_full":measure_state(before,moderate,proof,points,camera)}
    for arm,reference in (("light_half",half_body["marked_target_measurement"]),
                          ("moderate_full",b_body["strength_feasibility"]["options"][0]["markers"])):
        must(all(near(native["actual_outward_since_bind_mm"],reported["axial_change_mm"],1e-12)
                 for native,reported in zip(evidence[arm]["marks"],reference,strict=True)),
             "Recorded original mark strength does not match independent native position")
    dump(output,{"status":"frozen_historical_yunhex_native_controls","input":pin(REGISTRY),"source":source["asset"],
                 "same_camera_registration_sha256":targets["camera_registration_sha256"],
                 "same_native_registration_sha256":targets["registration_sha256"],
                 "same_base_geometry_sha256":source["base_geometry_sha256"],
                 "actual_camera_shapes":camera,"base_native":pin(b_source),"marks":evidence,
                 "light":{"writer_preview":pin(half_original_write),"registered_live_measure":pin(half_read),
                          "saved":half_file,"saved_verification":pin(saved_light),"independent_saved_native":pin(half_native),
                          "evaluated_geometry_sha256":half_body[GEOMETRY_FIELD]},
                 "moderate":{"writer_preview":pin(b_original_write),"same_source_read":pin(b_base),
                             "actual_preview_native":pin(b_preview),"independent_saved_native":b_closed["historical_cold_native"],
                             "evaluated_geometry_sha256":b_write["body"][GEOMETRY_FIELD]},
                 "no_healthy_reference_accessed":True,"elapsed_ns":perf_counter_ns()-started})


def native_chain(leaf,arm,*,formal=False):
    previous=ROOT/"geometry/FROZEN_HISTORICAL_001.json"
    archived=read(previous)
    path=leaf/"NATIVE_BEFORE.npz"
    actual=leaf/"NATIVE_ACTIVE_DRAFT.npz"
    after=leaf/"NATIVE_AFTER_MARK_READ.npz"
    reverted=leaf/"NATIVE_AFTER_REVERT.npz"
    before,draft,post_read,rolled=[loaded(q) for q in (path,actual,after,reverted)]
    expected=loaded(archived["light" if arm=="light_half" else "moderate"]["independent_saved_native"])
    expected_hash=archived["light" if arm=="light_half" else "moderate"][GEOMETRY_FIELD]
    must(same(before,loaded(archived["base_native"])) and same(draft,expected)
         and same(draft,post_read) and same(before,rolled) and not same(before,draft),
         "Actual runtime active/reported/rolled geometry chain failed")
    chain={"fixed_prior_native":pin(previous),"before":pin(path),"active":pin(actual),"after_read":pin(after),
           "after_revert":pin(reverted),"matches_independent_saved_native":True}
    if formal:
        post_model=leaf/"NATIVE_AFTER_MODEL_OR_CONTROL.npz"
        must(same(draft,loaded(post_model)),"Actual model round altered independently recorded native working shape")
        chain["after_actual_model_turn"]=pin(post_model)
    return archived,expected_hash,before,draft,chain


def check_active_packet(body,archived,expected_hash,expected):
    check=body["current_mark_readback"]
    raw=body["target_evidence"]
    must(not body["wrote_shape_key"] and body[BASE_FIELD]==archived["same_base_geometry_sha256"]
         and body[GEOMETRY_FIELD]==expected_hash and check["current_state"]=="active_preview"
         and isinstance(check["preview_ref"],str) and check["trial_attempts_remaining"]==0
         and check["healthy_ideal_depth"]["status"]=="unknown"
         and raw["cameras"]==archived["actual_camera_shapes"]
         and check["registration_sha256"]==archived["same_native_registration_sha256"]
         and check["camera_registration_sha256"]==archived["same_camera_registration_sha256"],
         "Actual current shape the tool reported is not the bound draft")
    match=crosscheck(body,expected)
    marks={mark["triangle"]:mark for mark in raw["points"]}
    for point in expected["marks"]:
        row=marks[point["triangle"]]
        must(near(row["current_world"],point["actual_world"],1e-12)
             and all(row["views"][name]["native_source_ray"]=="same_open_triangle"
                     for name in ("front","target_angle")),"Actual marked point ray or live geometry differs")
    forecast=body.get("prestroke_check")
    must("strength_feasibility" not in body and (forecast is None or (
         forecast["trial_attempts_remaining"]==0 and forecast["decision"]=="trial_attempt_limit_reached")),
         "The live read treated an exhausted prediction as authorized")
    return match


def live_draft(leaf,arm,wire):
    """Recompute one live measured packet from its actually staged native arrays."""
    started=perf_counter_ns()
    archived,expected_hash,before,draft,chain=native_chain(leaf,arm)
    _,proof,points=approved()
    body=read(wire)["body"]
    fresh=measure_state(before,draft,proof,points,archived["actual_camera_shapes"])
    match=check_active_packet(body,archived,expected_hash,fresh)
    return {"status":"valid_actual_active_readback_and_exact_revert","state":arm,**chain,
            "ordinary_mark_receipt":pin(wire),"actual_measured":fresh,"measured_identity":match,
            "elapsed_ns":perf_counter_ns()-started}


def formal_draft(leaf,arm):
    start=perf_counter_ns()
    result=read(leaf/"RESULT.json")
    must(result["observed_turn_submissions"]==1 and result["custody_pass"],"Actual formal one-turn custody incomplete")
    archived,expected_hash,before,draft,chain=native_chain(leaf,arm,formal=True)
    _,proof,points=approved()
    expected=measure_state(before,draft,proof,points,archived["actual_camera_shapes"])
    contextual=read(leaf/"ACTUAL_LIVE_HANDOFF.json")["actual_issued_refs"]
    ledger=leaf/"PHASE_AND_BUDGET.json"
    ordinary=read(ledger)
    operator_ids={entry["provider"]["sequence"] for entry in ordinary["operator"]}
    formal=[row for row in ordinary["all"] if row["sequence"] not in operator_ids]
    admissions={row["sha256"]:row for row in formal}
    measured=[]
    rejected=[]
    for input_path in sorted((leaf/"service_wire").glob("*/IN.jsonl")):
        output=input_path.with_name("OUT.jsonl")
        results={packet.get("id"):packet for packet in map(json.loads,output.read_bytes().splitlines()) if "result" in packet}
        for raw in input_path.read_bytes().splitlines(keepends=True):
            digest=sha256(raw).hexdigest()
            if digest not in admissions:
                continue
            request=json.loads(raw)
            params=request.get("params",{})
            args=params.get("arguments",{})
            if request.get("method")!="tools/call" or params.get("name")!="human_eye_local_refine" or args.get("op")!="measure_sparse":
                continue
            if args.get("scope_ref")!=contextual["scope_ref"] or args.get("measurement_detail")!="points":
                continue
            ident=request["id"]
            packet=results[ident]["result"]
            if packet["isError"]:
                rejected.append({"input":pin(input_path),"output":pin(output),"call_id":ident,"request":args,"line_sha256":digest})
                continue
            body=json.loads(packet["content"][0]["text"])
            must(body["preview_ref"]==contextual["preview_ref"] and admissions[digest]["admitted"]
                 and admissions[digest]["wire_returned_ns"] is not None,
                 "Formal backend tied response to another active preview or reply")
            match=check_active_packet(body,archived,expected_hash,expected)
            measured.append({"input":pin(input_path),"output":pin(output),"call_id":ident,"request":args,"identity":match,
                             "line_sha256":digest})
    return {"status":"checked_actual_formal_native_and_service_readbacks","state":arm,**chain,
            "formal_budget_partition":pin(ledger),"actual_measured":expected,"production_relay_point_reply_count":len(measured),
            "rejected":rejected,"readbacks":measured,
            "does_not_by_itself_prove_model_consumption":True,"elapsed_ns":perf_counter_ns()-start}


def original_readbacks(output):
    start=perf_counter_ns()
    prior=read(ROOT/"geometry/FROZEN_HISTORICAL_001.json")
    yanyite=read(MODERATE/"geometry/PUBLIC_YANYITE_002.json")
    cases={}
    definitions=(("b_yanyite_002",(1,2),yanyite["marks"],None,yanyite["source"]),
                 ("b_occluded_001",(1,2),yanyite["marks"],37849,yanyite["source"]),
                 ("b_yunhex_001",(3,4),prior["marks"]["moderate_full"]["marks"],None,prior["base_native"]))
    for generation,slots,truth,blocked,reference in definitions:
        root=ROOT/"ordinary"/generation
        leaf=root/"B"
        before,after=(leaf/f"NATIVE_{suffix}.npz" for suffix in ("BEFORE","AFTER_ALL_REPLAYS"))
        must(read(root/"RESULT.json")["status"]=="pass" and same(loaded(before),loaded(after))
             and same(loaded(before),loaded(reference)),"Replayed read differs from source or changed live positions")
        records=[]
        for slot in slots:
            file=leaf/f"S{slot:02d}_POINTS.json"
            packet=read(file)
            body=packet["body"]
            check=body["current_mark_readback"]
            asked=packet["arguments"].get("strength")
            must(not packet["is_error"] and not body["wrote_shape_key"]
                 and check["current_state"]=="original_bound_shape" and check["preview_ref"] is None
                 and check["base_geometry_sha256"]==check["evaluated_geometry_sha256"]
                 and check["trial_attempts_remaining"]==1
                 and check["registered_mark_count"]==len(truth)
                 and check["measured_mark_count"]==len(truth)-int(blocked is not None)
                 and ("prestroke_check" in body)==(asked is not None),"Replayed original and forecast roles disagree")
            for result,expected in zip(check["marks"],truth,strict=True):
                row=expected.get("source_triangle",expected.get("triangle"))
                must(result["triangle"]==row,"Replayed request returned a different material mark")
                if row==blocked:
                    must(result["visibility"]=={"status":"unknown","view_issues":{"front":"foreground_first_hit"}}
                         and not any(k in result for k in ("actual_outward_since_bind_mm","actual_lateral_since_bind_mm",
                             "actual_remaining_to_authored_interval_mm","authored_outward_interval_mm")),
                         "Replayed occluded point supplied unauthenticated current values")
                else:
                    interval=expected.get("common_target_interval_mm",expected.get("authored_outward_interval_mm"))
                    must(result["visibility"]["status"]=="verified" and result["actual_outward_since_bind_mm"]==0.
                         and result["actual_lateral_since_bind_mm"]==0.
                         and near(result["authored_outward_interval_mm"],interval)
                         and near(result["actual_remaining_to_authored_interval_mm"],interval)
                         and not result["lower_endpoint_within_arrival_tolerance"]
                         and not result["whole_interval_within_arrival_tolerance"],"Replayed zero-state authored interval differs")
            records.append({"receipt":pin(file),"verified_visible_count":check["measured_mark_count"],
                            "explicit_forecast_strength":asked,"forecast":body.get("prestroke_check",{}).get("decision")})
        cases[generation]={"receipts":records,"source":pin(before),"exact_repeat":pin(after),"unknown_triangle":blocked}
    dump(output,{"status":"passed_four_true_replayed_request_numerics_plus_two_foreground_controls",
                 "recovered_earlier_serialize_error":pin(ROOT/"ordinary/b_yanyite_001/B/native/GUI.stderr.txt"),
                 "rows":cases,"elapsed_ns":perf_counter_ns()-start})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--leaf",type=Path)
    parser.add_argument("--arm",choices=("light_half","moderate_full"))
    parser.add_argument("--wire",type=Path)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--original-readbacks",action="store_true")
    parser.add_argument("--formal",action="store_true")
    opts=parser.parse_args()
    if opts.leaf:
        must(opts.arm and (opts.formal or opts.wire),"Provide a documented live arm and exact ordinary receipt")
        phase="FORMAL" if opts.formal else "ACTUAL"
        body=formal_draft(opts.leaf,opts.arm) if opts.formal else live_draft(opts.leaf,opts.arm,opts.wire)
        dump(opts.output or ROOT/"geometry"/(opts.arm.upper()+f"_{phase}_001.json"),body)
    elif opts.original_readbacks:
        original_readbacks(opts.output or ROOT/"geometry"/"REPLAY_NUMERICS_001.json")
    else:
        archive(opts.output or ROOT/"geometry/FROZEN_HISTORICAL_001.json")
