"""Close the 013 independent review using exact app frames, costs and reopened output."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from pathlib import Path
from statistics import median

import numpy as np

from fixture_freeze import ROOT, pin, read, save
from fixture_score import checked, score
from fixture_truth import rgba
from score_packets import LOCK, SCORING, SEALED


def relative(posted, observed):
    return None if observed is None or posted is None else observed-posted


def evidence(packet, grade):
    if not grade.get("decision_correct"):
        return None
    picked=tuple(grade["proof_items"])
    match=[proof for proof in packet["proofs"] if tuple(proof["items"])==picked]
    if len(match)!=1:
        raise ValueError("Review cites no unique observed source-grounded proof")
    if match[0].get("manual_semantics_required") and not grade.get("numeric_justification"):
        raise ValueError("A numeric reply needs an actual binding from its emitted text")
    return match[0]


def first_statement(packet, grade, bound):
    if bound is None:
        return None,None
    timing=grade.get("first_visible")
    if timing is None:
        return None,grade.get("timing_limit")
    stream,=[row for row in packet["streams"] if row["id"]==timing["item"]]
    assert stream["exact_stream"]
    prefix=""
    for frame in stream["deltas"]:
        prefix+=frame["delta"]
        if frame["offset"]==timing["offset"]:
            assert prefix==timing["exact_prefix"] and frame["at_ns"]>=bound["time_ns"]
            return frame["at_ns"],None
    raise ValueError("Reviewed first phrase missing from exact raw stream")


def assess_delivery(packet, truth_path, case, text_status, mode):
    ops=read(checked(packet["operations"]))
    if mode!="edit":
        return None
    ref=ops["native"]["delivery"]
    committed=ops["native"]["committed"]
    if not ref and not committed:
        return dict(score="fail",reason="no_verified_native_commit_or_delivery")
    if ref:
        result=read(checked(ref))
        assert result["public"]["status"]=="delivery_complete" and result["public"]["independently_reopened"]
        before=checked(result["images"][0])
        matched=[call["closed_ns"] for call in packet["business_calls"] if call["name"]=="blender_deliver"
                 and call["reply"].get("saved_sha256")==result["saved"]["sha256"]]
        evidence_time=next(iter(matched),None)
    else:
        result=read(checked(committed))
        assert result["public"]["status"]=="saved_and_independently_reopened"
        before=checked(committed).parent/"images/current.png"
        extent=sha256(np.ascontiguousarray(rgba(checked(result["readback"]["front"]))).tobytes()).hexdigest()
        applied_at=[call["closed_ns"] for call in packet["business_calls"] if call["name"]=="blender_apply"
                    and call["reply"].get("saved_sha256")==result["saved"]["sha256"]]
        evidence_time=next((call["closed_ns"] for call in packet["business_calls"] if call["name"]=="blender_scene"
                            and applied_at and call["closed_ns"]>=applied_at[0]
                            and extent in call["emitted_decoded_rgba_sha256"]),None)
    reopened=result["readback"]
    assert reopened["input"]==result["saved"]
    assert packet["attempt"]
    proc=checked(reopened["geometry"]).parent/"PROCESS.json"
    reopening=read(proc)
    actual=read(checked(packet["attempt"]))
    assert reopening["pid"]!=actual["owned_blender_pid"]
    assert checked(reopened["geometry"]).with_suffix(".json")==checked(reopened["source_metadata"])
    if ref:
        assert checked(reopened["front"])==checked(result["images"][1])
    expected=read(truth_path)["slots"][case]
    choice="local_deviation" if expected["changed"] else "no_change"
    value=score(truth_path,case,before,checked(reopened["front"]),
                checked(reopened["geometry"]),{"status":choice},require_locator=False)
    scientific=value["score"]
    return dict(**{**value, "score":"pass" if scientific=="pass" and evidence_time is not None and text_status else "fail"},
        physical_output_score=scientific, delivered=ref, native_commit=committed,
        delivery_kind="combined_readback" if ref else "native_apply_and_following_scene_read",
        delivery_tool_result_time_ns=evidence_time, separate_reopen_process=pin(proc))


def score_case(trial, packet, assessment, truth_path, mode):
    row=dict(id=trial["id"],arm=trial["arm"],fixture=trial["fixture_id"],pair=trial["pair"],mode=mode,
            attempts=trial.get("attempts",[]),submitted=trial.get("observed_turn_submissions"),
            status=trial["status"],quality_pass=False,decision_pass=False)
    if not packet.get("attempt") or (packet.get("operations") is None):
        return dict(**row,reason=packet.get("reason","unsent_or_no_observed_qualified_tool_wire"))
    attempt=read(checked(packet["attempt"]))
    op=read(checked(packet["operations"]))
    final=[stream for stream in packet["streams"] if stream["phase"]=="final_answer"]
    if not final:
        final=[stream for stream in packet["streams"] if stream["phase"] is None]
    reviewed=bool(assessment.get("final_answer_correct"))
    if reviewed:
        assert final and final[-1]["text"]==assessment["exact_final"]
        assert assessment.get("reason")
    ground=evidence(packet,assessment)
    verified_first,timing_limit=first_statement(packet,assessment,ground)
    decision=bool(assessment.get("decision_correct") and ground and (verified_first is not None or timing_limit))
    final_source=bool(ground and final and final[-1]["end_ns"]>=ground["time_ns"])
    good=bool(reviewed and final_source and trial["status"]=="pass")
    if mode=="read_only":
        good &= packet.get("readonly_no_write_observed") is True
    quality=assess_delivery(packet,truth_path,trial["fixture_id"],good,mode)
    if mode=="edit":
        good &= quality is not None and quality["score"]=="pass"
    proof_ids=set(ground.get("items",[]) if ground else [])
    candidate=[row for row in packet["business_calls"] if row["name"]=="find_reference_contour"]
    source_ids={x["id"] for x in candidate}
    proposals={r["reply"].get("proposal") for r in candidate if isinstance(r["reply"].get("proposal"),str)}
    applied=any(used["name"]=="blender_apply" and used["actual_arguments"].get("proposal") in proposals
                for used in packet["business_calls"])
    posted=packet["first_posted_ns"]
    keys=("phase_ns","visible_token_usage","internal_provider_charge","app_reported_route_events")
    summary={k:op.get(k) for k in keys}
    native_sizes={}
    for call in packet["business_calls"]:
        for job in call["native"]:
            for k,v in job["sizes"].items():
                if type(v) is int:
                    native_sizes[k]=native_sizes.get(k,0)+v
    client=op["client"]
    view_size=read(truth_path)["normal_projection_bbox"]
    windows=[r["reply"]["focus"]["window"] for r in candidate if (r["reply"].get("focus") or {}).get("window")]
    scene_box_area=(view_size[3]-view_size[1])*(view_size[2]-view_size[0])
    return dict(**{**row,"quality_pass":good,"decision_pass":decision}, final_answer_correct=reviewed, checked_final_text=final[-1]["text"] if final else None,
      reason=assessment.get("reason"), evidence=ground, signed_semantic_review=assessment,
      deltas_from_submit_ns={"first_scene_request":relative(posted,op["first_scene_attempt_ns"]),
         "first_sufficient_evidence":relative(posted,ground["time_ns"] if ground else None),
         "first_readable_grounded_correct_decision":relative(posted,verified_first),
         "verified_visible_final":relative(posted,final[-1]["end_ns"] if final else None),
         "end_of_model_turn":relative(posted,op["terminal_ns"]),
         "accepted_delivery":relative(posted,quality.get("delivery_tool_result_time_ns")) if quality and quality["score"]=="pass" else None,
         "cleanup_complete":relative(posted,attempt["end_ns"])},
      timing_limit=timing_limit, native_quality_assessment=quality,
      all_observed_model_tool_calls=len(client["app_tool_items"]),
      candidate_called=len(candidate), candidate_qualified_evidence_reads=len(packet["candidate_appearance_reads"]),
      candidate_detail_reads=sum(row["detail_read"] for row in packet["candidate_appearance_reads"]),
      candidate_used_for_grounding=bool(proof_ids&source_ids), candidate_proposal_applied=applied,
      first_candidate_brief_body_bytes=next((r["response_bytes"] for r in candidate if not r["actual_arguments"].get("evidence_ref")),None),
      candidate_window_area_fractions=[(r-l)*(b-t)/scene_box_area for l,t,r,b in windows],
      private_full_native_bytes_at_candidate=[v["source"]["bytes"] for c in candidate for v in c["native"] if v["operation"]=="contour"],
      embedded_image_metrics={name:client.get(name) for name in ("response_text_bytes","images_received","unique_image_count",
                         "repeat_image_count","png_bytes_received","png_unique_bytes")},
      internal_geometry_and_render_totals=native_sizes,
      broker_and_app_image_metrics=packet["images_wire_summary"],
      native_cost={k: op["native"].get(k) for k in ("observed_backend_job_count","native_socket_wall_ns_sum","native_socket_tx_rx_bytes")},
      cost=summary, owned_source_normal_cleanup=bool(attempt.get("gui_close",{}).get("process_reaped")
              and not attempt.get("gui_close",{}).get("released_port",{}).get("any_listener")
              and attempt.get("app_close",{}).get("readers_joined") and attempt["app_close"].get("exit_code")==0),
      attempt_receipt=packet["attempt"])


def compare_pairs(rows,cases):
    table=[]
    for index,spec in enumerate(cases,1):
        a,=[row for row in rows if row["pair"]==index and row["arm"]=="A"]
        b,=[row for row in rows if row["pair"]==index and row["arm"]=="B"]
        same=a["quality_pass"] and b["quality_pass"]
        same_decision=a["decision_pass"] and b["decision_pass"]
        read_clock="first_readable_grounded_correct_decision"
        left=a.get("deltas_from_submit_ns",{}).get(read_clock)
        right=b.get("deltas_from_submit_ns",{}).get(read_clock)
        nums=[((row.get("cost") or {}).get("visible_token_usage") or {}).get("inputTokens") for row in (a,b)]
        table.append(dict(pair=index,A=a["id"],B=b["id"],changed=spec["changed"],clutter=spec["clutter"],
           both_quality_pass=same, both_decisions_pass=same_decision,
           same_decision_time_A_minus_B_ns=(left-right if same_decision and left is not None and right is not None else None),
           qualified_time_grounded_difference_A_minus_B_ns=(left-right if same and left is not None and right is not None else None),
           actual_model_input_tokens_A_B=nums))
    same_values=[r["qualified_time_grounded_difference_A_minus_B_ns"] for r in table if r["qualified_time_grounded_difference_A_minus_B_ns"] is not None]
    decision_values=[r["same_decision_time_A_minus_B_ns"] for r in table if r["same_decision_time_A_minus_B_ns"] is not None]
    background={}
    decision_background={}
    key="first_readable_grounded_correct_decision"
    for state in (False,True):
        group=[r for r in cases if r["changed"]==state]
        simple,complexity=([r["slot"] for r in group if r["clutter"]==value][0] for value in (False,True))
        arm_delta={}
        decision_delta={}
        for arm in "AB":
            l,r=([row for row in rows if row["arm"]==arm and row["fixture"]==sample][0] for sample in (simple,complexity))
            a,b=(x.get("deltas_from_submit_ns",{}).get(key) for x in (l,r))
            arm_delta[arm]=b-a if all(x["quality_pass"] for x in (l,r)) and a is not None and b is not None else None
            decision_delta[arm]=b-a if all(x["decision_pass"] for x in (l,r)) and a is not None and b is not None else None
        scenario="changed" if state else "normal"
        background[scenario]=arm_delta
        decision_background[scenario]=decision_delta
    return dict(pairs=table,comparable_count=len(same_values),paired_median_earlier_ns=median(same_values) if same_values else None,
                same_decision_comparable_count=len(decision_values),
                same_decision_paired_median_earlier_ns=median(decision_values) if decision_values else None,
                complex_minus_simple_wait_ns=background,complex_minus_simple_decision_only_wait_ns=decision_background)


def summarize(review_path, formal_path=SEALED, scoring_path=SCORING):
    formal=read(formal_path)
    packet_index=scoring_path/"packets/RESULT.json"
    choices = read(review_path)
    fixtures = read(LOCK)
    packets = read(packet_index)
    truth=checked(fixtures["physical_truth"]["holdout"])
    assert packets["formal"]==pin(formal_path)
    align=choices["slots"]
    actual=[]
    for row, packet in zip(formal["slots"],packets["slots"],strict=True):
        evidence=read(checked(packet))
        assert evidence["slot"]==row["id"]
        value=score_case(row,evidence,align.get(row["id"],{}),truth,formal["mode"])
        actual.append(value)
    result=dict(status="reviewed",mode=formal["mode"],formal=pin(formal_path),review=pin(review_path),packets=pin(packet_index),
       planned_pairs=4,planned_slots=8,actual_submissions=formal["model_turns_submitted"],
       quality_pass_slots=sum(row["quality_pass"] for row in actual),
       decision_pass_slots=sum(row["decision_pass"] for row in actual),
       geometry_qualified_slots=sum((row.get("native_quality_assessment") or {}).get("physical_output_score")=="pass" for row in actual),
       pair_comparisons=compare_pairs(actual,fixtures["cases"]),slots=actual,paid_api_calls=0)
    target=save(scoring_path/"RESULT.json",result)
    with (scoring_path/"RESULT.csv").open("x",encoding="utf-8-sig",newline="") as handle:
        records=csv.DictWriter(handle,fieldnames=["id","arm","pair","fixture","submitted","decision_pass","quality_pass",
             "first_scene_request","first_sufficient_evidence","first_readable_grounded_correct_decision",
             "verified_visible_final","accepted_delivery","cleanup_complete","candidate_called","candidate_detail_reads",
             "candidate_used_for_grounding","candidate_proposal_applied","input_tokens"],extrasaction="ignore")
        records.writeheader()
        for row in actual:
            token=(row.get("cost") or {}).get("visible_token_usage") or {}
            records.writerow({**row,**row.get("deltas_from_submit_ns",{}),"input_tokens":token.get("inputTokens")})
    return target


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review",type=Path,required=True)
    parser.add_argument("--formal",type=Path,default=SEALED)
    parser.add_argument("--scoring-dir",type=Path,default=SCORING)
    args=parser.parse_args()
    print(summarize(args.review,args.formal,args.scoring_dir))
