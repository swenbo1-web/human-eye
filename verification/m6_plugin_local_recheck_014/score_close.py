"""Score the fixed 014 matrix, separating scene proof, artifacts, final delivery and tokens."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import traceback

import numpy as np

from score_collect import FORMAL, LOCK, RESULTS
from score_freeze import verify
from fixture_freeze import pin, read, save
from fixture_score import checked
from fixture_truth import rgba, rows_for
import score_formal as prior
from score_recheck import verify_rechecks

BASE_DELIVERY = prior.assess_delivery


def observed_user_evidence(packet, truth, case, text_status, mode):
    result=BASE_DELIVERY(packet,truth,case,text_status,mode)
    if not result or result.get("score")=="pass" or result.get("physical_output_score")!="pass":
        return result
    direct=next((v for v in packet["qualified_rechecks"] if v["kind"]=="post_apply"
                 and v["status"]=="pass"),None)
    if direct and packet["case_review"].get("cites_matching_post_apply_measurement"):
        result.update(score="pass" if text_status else "fail",delivery_kind="native_apply_and_matching_local_recheck",
                      delivery_tool_result_time_ns=direct["at_ns"])
    return result


def relative(start,stamp):
    return None if start is None or stamp is None else stamp-start


def file_receipt(packet,quality):
    document=quality or {}
    refs=[document.get(k) for k in ("delivered","native_commit") if document.get(k)]
    hashes={read(checked(r))["saved"]["sha256"] for r in refs}
    if not hashes:
        return None
    return next((row["at_ns"] for row in packet["tool_activity"]["calls"]
        if row["tool"] in ("blender_apply","blender_deliver") and row["verified_broker_response"]
        and row["body"].get("saved_sha256") in hashes),None)


def recorded_cpu(row):
    item=next((job.get("service_receipt") for job in row.get("tool_activity",{}).get("calls",[])
             if job.get("service_receipt")),None)
    if not item:
        return []
    owner=checked(item).parents[2]
    files=[]
    for path in owner.glob("business/*/executor/EXECUTION.json"):
        value=read(path)
        visible={k:value[k] for k in ("JSON_encode_CPU_s","cpu_s","CPU_s","wall_s") if k in value}
        child=value.get("worker")
        worker={k:v for k,v in child.items() if "cpu" in k.lower() and type(v) in (int,float)} if isinstance(child,dict) else {}
        files.append(dict(receipt=pin(path),stage=visible,worker=worker))
    return files


def recheck_cost(packet):
    markers=[]
    for call in packet.get("tool_activity",{}).get("calls",[]):
        response=call.get("service_receipt")
        if not response:
            continue
        work=checked(response).parent
        for name in ("CROP_WORK.json","PIXEL_WORK.json","LOCAL_RECHECK.json","LOCAL_BEFORE_CAPTURE_UNAVAILABLE.json"):
            path=work/name
            if path.is_file():
                data=read(path)
                counted={k:v for k,v in data.items() if k.endswith("_ns")
                      or k in ("count","decoded_frames","live_extra_source_expansions","extra_render","error","reason")}
                markers.append(dict(item=call["item"],trigger=call["tool"],scope="014_local_encoding_or_binding",
                                    evidence=pin(path),work=counted))
        for job in sorted(work.iterdir()):
            if not job.is_dir():
                continue
            scope=("014_additional_native"
                  if job.name in ("local_state","local_recheck","local_render") else "original_shared_native_path")
            for path in (job/"LOCAL_NORMAL.json",job/"BLENDER_RESULT.json",job/"CLOCK.json"):
                if path.is_file():
                    data=read(path)
                    counted={k:v for k,v in data.items() if k.endswith("_ns") or k.startswith("extra_")
                          or k in ("scene_rays","source_expansions","expanded_vertices","expanded_triangles",
                                    "witness_bvh_builds","render_invoked","tx_bytes","rx_bytes","received_status")}
                    kind="014_initial_trace_from_common_contour" if path.name=="LOCAL_NORMAL.json" else scope
                    markers.append(dict(item=call["item"],trigger=call["tool"],stage=job.name,scope=kind,
                                        evidence=pin(path),work=counted))
    return markers


def attempt_cost(receipt):
    path=checked(receipt)
    value=read(path)
    stages={}
    for scope,location in (("owned_app_job","APP_CPU.json"),("owned_main_gui","native/GUI_CPU.json"),
                           ("local_parent_controller","CONTROLLER_CPU.json")):
        entry=path.parent/location
        if entry.is_file():
            raw=read(entry)
            status="unavailable"
            if type(raw.get("cpu_ns")) is int:
                status=("lower_bound_active_children" if scope=="owned_app_job" and not raw.get("jobs_are_already_reaped")
                        else "lower_bound_main_gui_still_active" if scope=="owned_main_gui" and raw.get("exit_code") is None
                        else "observed")
            stages[scope]=dict(receipt=pin(entry),status=status,cpu_ns=raw.get("cpu_ns"),wall_ns=raw.get("wall_ns"))
        else:
            stages[scope]=dict(status="receipt_unavailable",cpu_ns=None,wall_ns=None)
    return dict(status=value.get("status"),elapsed_ns=relative(value.get("began_ns"),value.get("end_ns")),
                model_intent=value.get("model_intent"),app_close=value.get("app_close"),
                gui_close=value.get("gui_close"),cpu_accounting=stages)


def cell_cost(attempts):
    stages={}
    for scope in ("owned_app_job","owned_main_gui","local_parent_controller"):
        measured=[attempt["cpu_accounting"][scope]["cpu_ns"] for attempt in attempts]
        known=[v for v in measured if type(v) is int]
        terminal=sum(attempt["cpu_accounting"][scope]["status"]=="observed" for attempt in attempts)
        stages[scope]=dict(known_attempts=len(known),allocated_attempts=len(attempts),
                           terminal_scopes=terminal,cpu_ns_sum=sum(known) if known else None)
    wall=[value["elapsed_ns"] for value in attempts if type(value["elapsed_ns"]) is int]
    return dict(owned_trial_wall_ns_sum=sum(wall) if wall else None,
                ownership_scopes_not_summed=stages)


def signed_fixture(case,target):
    if not case["changed"]:
        return None
    selected=target["slots"][case["slot"]]["fixture_png"]
    reference=target["reference"]
    box=target["evaluation_clip"]
    before,present=rows_for(rgba(checked(selected))[...,3],box)
    ref,visible=rows_for(rgba(checked(reference))[...,3],box)
    col=target["plotting_side_column"]
    indices=np.asarray(target["visible_deviation_rows"],dtype=np.int64)-box[1]
    assert np.all(present[indices] & visible[indices])
    delta=before[indices,col]-ref[indices,col]
    signed=-delta if col==0 else delta
    return dict(before_frame=selected,reference=reference,side=["image_left","image_right"][col],
                known_rows=len(indices),before_minus_reference_x_range_px=[int(delta.min()),int(delta.max())],
                outward_rows=int(np.count_nonzero(signed>0)),inward_rows=int(np.count_nonzero(signed<0)),
                no_shift_rows=int(np.count_nonzero(signed==0)))


def row_for(trial,packet,review,truth,case):
    physical=read(truth)
    packet["qualified_rechecks"]=verify_rechecks(packet,physical)
    packet["case_review"]=review
    row=prior.score_case(trial,packet,review,truth,"edit")
    cols=row.get("deltas_from_submit_ns",{})
    focused=packet["qualified_rechecks"]
    passed=[value for value in focused if value["status"]=="pass"]
    scopes=packet.get("tool_activity",{}).get("calls",[])
    requests=[call for call in scopes if call.get("direction") in ("normal_image_detail","post_apply_current")]
    verdict=row.get("native_quality_assessment") or {}
    verified_delivery=verdict.get("delivery_tool_result_time_ns") is not None
    text=bool(row.get("final_answer_correct"))
    decision=bool(row.get("decision_pass"))
    before_after=verified_delivery and bool(review.get("before_after_evidence_correct"))
    geometry=verdict.get("physical_output_score")=="pass"
    wait=cols.get("verified_visible_final")
    tool_read_seen=bool(passed)
    final_complete=(geometry and text and before_after and decision and trial.get("status")=="pass")
    images=[im for call in scopes for im in call["broker_image_metrics"]]
    crop_bytes=0
    crop_count=0
    for request in scopes:
        img=request["broker_image_metrics"]
        if request["tool"]=="find_reference_contour" and img:
            crop_bytes+=sum(x["bytes"] for x in img)
            crop_count+=len(img)
    total_png=sum(x["bytes"] for x in images)
    usage=(row.get("cost") or {}).get("visible_token_usage") or {}
    tokens={name:usage.get(name) for name in ("totalTokens","inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens")}
    if tokens["inputTokens"] is not None and tokens["cachedInputTokens"] is not None:
        tokens["uncachedInputTokens"]=tokens["inputTokens"]-tokens["cachedInputTokens"]
    else:
        tokens["uncachedInputTokens"]=None
    independently_sufficient=[proof["time_ns"] for proof in packet.get("proofs",[])
                             if not proof.get("manual_semantics_required")]
    if row.get("evidence"):
        independently_sufficient.append(row["evidence"]["time_ns"])
    sufficient=relative(packet.get("first_posted_ns"),min(independently_sufficient) if independently_sufficient else None)
    attempt_costs=[attempt_cost(receipt) for receipt in trial.get("attempts",[])]
    return dict(**{**row,"quality_pass":final_complete}, changed=case["changed"], clutter=case["clutter"],
         disposition_correct=review.get("disposition_correct",decision), signed_initial_fixture=signed_fixture(case,physical),
         qualified_geometry=geometry, correct_final_text=text, supplied_before_after_evidence=before_after,
         qualified_rechecks=focused, at_least_one_qualified_recheck=tool_read_seen,
         natural_recheck_attempts=len(requests), natural_qualified_recheck_count=len(passed),
         request_failures=sum(bool(c["tool_error"] or c["returned_unknown"]) for c in requests),
         contour_reads_after_error=sum(c["after_previous_contour_failure"] for c in scopes),
         all_contour_attempts=sum(c["tool"]=="find_reference_contour" for c in scopes),
         timestamps={**cols,"first_sufficient_evidence":sufficient,
             "first_qualified_local_recheck":relative(packet.get("first_posted_ns"),
             next((v["at_ns"] for v in passed),None)),"file_returned":relative(packet.get("first_posted_ns"),file_receipt(packet,verdict)),
             "complete_user_final_wait":wait if final_complete else None},all_attempt_runtime=attempt_costs,
         file_response_identity="observed saved SHA with local Blender pin" if file_receipt(packet,verdict) is not None else None,
         cell_measured_cost=cell_cost(attempt_costs),provider_usage=tokens,
         declared_CPU_scope="Actual owned Windows app job, actual main GUI and parent wrapper count separately. Numeric/codec measures can overlap; provider CPU is unavailable.",
         numeric_child_cpu_and_wall=recorded_cpu(packet), recheck_native_and_encode_cost=recheck_cost(packet),
         full_frame_images_broker_count=len(images)-crop_count,full_frame_images_broker_bytes=total_png-crop_bytes,
         crop_images_broker_count=crop_count,crop_images_broker_bytes=crop_bytes,
         repeat_images_broker_count=len(images)-len({x["sha256"] for x in images}),
         exact_app_all_tools_bytes=sum(c["actual_app_projection_bytes"] for c in scopes),
         model_provider_png_visibility=None, attempts_raw=scopes)


def pair_rows(rows,cases):
    groups=[]
    qualifying=[]
    for i,case in enumerate(cases,1):
        a,=[r for r in rows if r["arm"]=="A" and r["pair"]==i]
        b,=[r for r in rows if r["arm"]=="B" and r["pair"]==i]
        equal=a.get("quality_pass") and b.get("quality_pass")
        ta,tb=(r.get("provider_usage",{}).get("inputTokens") for r in (a,b))
        wa,wb=(r.get("timestamps",{}).get("verified_visible_final") for r in (a,b))
        sensitivity=(ta-tb)/ta if isinstance(ta,int) and ta>0 and isinstance(tb,int) else None
        delta=wb-wa if wa is not None and wb is not None else None
        counts=(a.get("natural_qualified_recheck_count",0),b.get("natural_qualified_recheck_count",0))
        record=dict(pair=i,changed=case["changed"],clutter=case["clutter"],A=a["id"],B=b["id"],
           complete_quality_equivalent=equal, input_tokens_A_B=[ta,tb],raw_paired_fractional_input_saving=sensitivity,
           final_wait_A_B_ns=[wa,wb],raw_delta_wait_B_minus_A_ns=delta,
           measured_full_owned_windows_A_B=[row.get("cell_measured_cost") for row in (a,b)],
           qualified_pair_fractional_input_saving=sensitivity if equal else None,
           qualified_pair_delta_wait_B_minus_A_ns=delta if equal else None,
           independent_local_rechecks_A_B=list(counts),
           A_quality_flags={key:a.get(key) for key in ("qualified_geometry","correct_final_text","supplied_before_after_evidence","quality_pass")},
           B_quality_flags={key:b.get(key) for key in ("qualified_geometry","correct_final_text","supplied_before_after_evidence","quality_pass")})
        groups.append(record)
        if equal and sensitivity is not None and delta is not None:
            qualifying.append(record)
    savings=[r["qualified_pair_fractional_input_saving"] for r in qualifying]
    waits=[r["qualified_pair_delta_wait_B_minus_A_ns"] for r in qualifying]
    used={name:sum(row.get("at_least_one_qualified_recheck") is True for row in rows
                    if row["arm"]=="B" and row.get("changed")==changed)
          for name,changed in (("normal",False),("changed",True))}
    flags=dict(all_four_complete_quality_equal=all(r["complete_quality_equivalent"] for r in groups),
         at_least_three_actual_input_reductions=sum(x>0 for x in savings)>=3,
         all_four_input_and_median_at_least_10_percent=len(savings)==4 and median(savings)>=.10,
         both_state_types_have_actual_B_use=all(used.values()),
         all_four_final_wait_median_no_regression=len(waits)==4 and median(waits)<=0)
    return dict(gate=flags,stable_input_saving_qualified=all(flags.values()), qualified_pair_count=len(qualifying),
       median_fractional_input_saving_among_comparable=median(savings) if savings else None,
       median_final_wait_delta_B_minus_A_ns_among_comparable=median(waits) if waits else None,
       naturally_used_B_slots_by_state=used,pairs=groups)


def totals(rows):
    report={}
    for arm in "AB":
        group=[r for r in rows if r["arm"]==arm]
        keys=("quality_pass","decision_pass","qualified_geometry","correct_final_text","supplied_before_after_evidence",
              "at_least_one_qualified_recheck","natural_recheck_attempts","natural_qualified_recheck_count",
              "owned_source_normal_cleanup","full_frame_images_broker_count","full_frame_images_broker_bytes",
              "crop_images_broker_count","crop_images_broker_bytes","repeat_images_broker_count","contour_reads_after_error")
        counts={k:sum(row.get(k) or 0 for row in group) for k in keys}
        roles={name:[row.get("provider_usage",{}).get(name) for row in group]
               for name in ("inputTokens","cachedInputTokens","uncachedInputTokens","outputTokens")}
        report[arm]=dict(allocated=len(group), counts=counts,reported_token_totals={
               name:dict(slots_known=sum(n is not None for n in values), sum_known=sum(n or 0 for n in values))
               for name,values in roles.items()})
    return report


def close(formal_path, output, semantic):
    start=perf_counter_ns()
    raw=read(formal_path)
    packet_index=output/"packets/RESULT.json"
    packets=read(packet_index)
    expected=read(LOCK)
    verify(expected["rules"])
    assert packets["formal"]==pin(formal_path)
    private_truth=checked(expected["physical_truth"])
    decisions=read(semantic)["slots"]
    rows=[]
    prior.assess_delivery=observed_user_evidence
    try:
        for trial,item in zip(raw["slots"],packets["slots"],strict=True):
            packet=read(checked(item))
            assert packet["slot"]==trial["id"]
            case=expected["case_types"][trial["pair"]-1]
            try:
                row=row_for(trial,packet,decisions.get(trial["id"],{}),private_truth,case)
            except Exception:
                row=dict(id=trial["id"],arm=trial["arm"],pair=trial["pair"],quality_pass=False,
                         audit_error=traceback.format_exc(),submitted=trial.get("observed_turn_submissions"))
            rows.append(row)
            print(trial["id"],row.get("decision_pass"),row["quality_pass"],row.get("natural_qualified_recheck_count"),flush=True)
    finally:
        prior.assess_delivery=BASE_DELIVERY
    result=save(output/"RESULT.json",dict(status="audit_error" if any(row.get("audit_error") for row in rows) else "scored",
         formal=pin(formal_path), packets=pin(packet_index), semantic_review=pin(semantic), rule=expected["rules"],
         formal_submissions=raw["model_turns_submitted"], rows=rows, denominator=8, pair_summary=pair_rows(rows,expected["case_types"]),
         by_arm=totals(rows), full_formal_elapsed_ns=raw["end_ns"]-raw["began_ns"],
         model_provider_charge=None, offline_scoring_ns=perf_counter_ns()-start))
    with (output/"RESULT.csv").open("x",encoding="utf-8-sig",newline="") as stream:
        cvs=csv.DictWriter(stream,fieldnames=("id","arm","pair","status","quality_pass","decision_pass",
          "qualified_geometry","correct_final_text","supplied_before_after_evidence","first_scene_request",
          "first_sufficient_evidence","first_readable_grounded_correct_decision","first_qualified_local_recheck",
          "file_returned","complete_user_final_wait","cleanup_complete","inputTokens","cachedInputTokens","uncachedInputTokens",
          "outputTokens","natural_recheck_attempts","natural_qualified_recheck_count","request_failures",
          "contour_reads_after_error","full_frame_images_broker_bytes","crop_images_broker_bytes","repeat_images_broker_count"),
          extrasaction="ignore")
        cvs.writeheader()
        for row in rows:
            cvs.writerow({**row,**row.get("provider_usage",{}),**row.get("timestamps",{})})
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--formal",type=Path,default=FORMAL)
    cli.add_argument("--out",type=Path,default=RESULTS)
    cli.add_argument("--semantic",type=Path,required=True)
    opts=cli.parse_args()
    print(close(opts.formal,opts.out,opts.semantic))
