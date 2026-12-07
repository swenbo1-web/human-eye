"""Prove the exact model-received selection, bounded effect, and read-only decision."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from rays090 import ROOT, assert_that, checked, pin, read, save


FORMAL=ROOT/"consumer/formal_001"


def blocks(slot):
    path=slot/"app_protocol/RX.jsonl"
    source=pin(path)
    stamp={row["offset"]:row["at_ns"] for line in path.with_name("RX_TIMES.jsonl").read_bytes().splitlines() if (row:=json.loads(line))}
    start=read(slot/"turn_1/TURN.json")["posted_ns"]
    decoder=json.JSONDecoder()
    with path.open("rb") as stream:
        while raw:=stream.readline():
            event=json.loads(raw)
            item=(event.get("params") or {}).get("item") or {}
            if event.get("method")!="rawResponseItem/completed" or item.get("type") not in {"custom_tool_call_output","function_call_output"}:
                continue
            offset=stream.tell()-len(raw)
            output=item.get("output")
            texts=[output] if isinstance(output,str) else [row.get("text") for row in output if isinstance(row,dict)]
            for text in texts:
                if not isinstance(text,str):
                    continue
                begin=text.find("{")
                if begin<0:
                    continue
                try:
                    data,_=decoder.raw_decode(text,begin)
                except ValueError:
                    continue
                if isinstance(data,dict):
                    yield data,{"wire":source,"actual_raw_offset":offset,"sha256":sha256(raw).hexdigest(),
                                "model_received_ns_from_actual_user_question":stamp[offset]-start}


def exact_request(stock):
    path=Path(stock["request_path"])
    rows=[json.loads(line) for line in path.read_bytes().splitlines(keepends=True)
          if stock["request_sha256"] in {sha256(line).hexdigest(),sha256(line.rstrip(b"\r\n")).hexdigest()}]
    row,=rows
    return row["params"]["arguments"]


def held_out(audit,stock,cold):
    preview=audit["actual_model_four_role_evidence"][0]
    draft=preview["actual_preview_ref"]
    picked=cold["model_selected_actual_same_material"]
    ordinary=next(row for row in stock["formal_requests"] if row["op"]=="prepare_reference_trial")
    action=exact_request(ordinary)
    proof, receipt=next((choice,frame) for projection,frame in blocks(FORMAL/"s01") if projection.get("status")=="regional_reference_compared"
                         for choice in projection["observation_to_trial"].get("candidates",[])
                         if {**choice["next_request"]["arguments"],"strength":"moderate"}==action)
    result, measured=next((card["reviewed_draft"]["measured_effect"],frame) for card,frame in blocks(FORMAL/"s01")
                          if card.get("status")=="preview_view" and card.get("preview_ref")==draft)
    before=picked["selected_point_signed_axial_offset_before_mm"]
    after=picked["selected_point_signed_axial_offset_after_mm"]
    known=result["historic_point_remaining"]
    assert_that(picked["same_original_material_proven"] and ordinary["returned_since_model_ns"]>receipt["model_received_ns_from_actual_user_question"] and
                proof["target_triangle"]==result["native_triangle"]==picked["independent_current_parent"] and
                abs(known["before_mm"]+before)<.0001 and abs(known["remaining_mm"]+after)<.0001 and
                measured["model_received_ns_from_actual_user_question"]==preview["actual_four_role_model_input_time_ns"],
                "The model did not actually receive a sufficient same-material point and its own finalized effect")
    decision=next(row for row in audit["actual_decision_tools"] if row["operation"]=="decide_preview" and
                  row["status"]=="verified" and row["actual_reply"]["preview_ref"]==draft)
    review=decision["actual_reply"]["review"]
    contact=review["checks"]["contact_and_face_orientation"]
    with np.load(checked(cold["native_arrays"]),allow_pickle=False) as n:
        diff=n["world_mm"]-n["zero_mm"]
        moved=np.any(diff!=0.,axis=1)
        changed=np.flatnonzero(moved[n["faces"]].any(axis=1))
        doses=np.linalg.norm(diff,axis=1)
        n_faces=len(n["faces"])
    assert_that(contact["changed_face_rows"]==changed.tolist() and contact["changed_vertex_count"]==moved.sum() and
                contact["status"]==contact["contacts"]["status"]==contact["flips"]["status"]=="pass" and
                contact["contacts"]["completed"] and contact["contacts"]["eligible_pairs"]==len(changed)*n_faces-len(changed)*(len(changed)+1)//2 and
                not any(contact["contacts"][key] for key in ("new_penetration_count","new_boundary_touch_count","unknown_pair_count")) and
                not any(contact["flips"][key] for key in ("fail_count","unknown_count")) and len(changed)==contact["flips"]["checked"],
                "Internal ordinary retain review was not on the same cold actual 64-point draft")
    final=checked(audit["answer"]).read_text(encoding="utf8")
    assert_that(all(text in final for text in ("1005, 575","0.132 mm","0.138 mm","0.875 mm","0.743 mm","64 个控制点",
                "单点差值")),"Model's actual final differs from the positively scored local measurements")
    return {"first_exact_sufficient_homologous_candidate_received":receipt,"actual_model_selected_one_of_issued_tool_candidates":proof,
            "actual_preparation_request":action,"same_draft_effect_and_photos_received":measured,"actual_model_wrapper_measured_effect":result,
            "closed_reopened_model_selected_effect":cold["model_direction_independent_score"]["native_axial_gain_mm"],
            "peak_motion_mm":float(doses.max()),"total_motion_mm":float(doses.sum()),
            "actual_integrated_retain_review_contacts_and_flips":contact,"verified_delivery_frame":decision["independent_exact_model_caption"],
            "profile_field_counts":{key:review["checks"][key] for key in ("unchanged_position_changed_corner_normals","max_evaluated_normal_delta_deg_on_fixed_positions")},
            "literal_user_response":audit["answer"],"literal_links":audit["actual_original_links_in_final"]}


def ambiguous(audit):
    evidence=[]
    for data,frame in blocks(FORMAL/"s02"):
        if data.get("status")!="regional_reference_compared":
            continue
        counts={role:data[role]["coverage"] for role in ("target","reference")}
        directions=data["repair_direction"]
        assert_that(all(row["attempted"]==81 and row["paired_same_material_location"]==0 for row in counts.values()) and
                    directions["status"]=="unknown" and not data["writes"] and not data["geometry_edit_authorized"],
                    "Read-only material ambiguity case acquired correspondence or edit permission")
        evidence.append({"actual_model_receipt":frame,"two_native_coverage_counts":counts,"signed_direction":directions,
                         "each_single_draft_trace_state":{role:data[role]["section"] for role in counts}})
    exact_state=audit["read_only_control"]
    user=checked(audit["answer"]).read_text(encoding="utf8")
    assert_that(len(evidence)==2 and exact_state["native_still_exact"] and not exact_state["write_operations_arrived_at_stock"] and
                exact_state["saved_count"]==0 and all(x in user for x in ("0/81","保留现稿","不能据旧稿")),
                "Model's true observed reply, retention and stop did not match the frozen negative control")
    return {"actual_first_sufficient_for_unknown_and_stop":evidence[0]["actual_model_receipt"],
            "both_actual_unknown_comparisons":evidence,"final":audit["answer"],"actual_native_unchanged":True,
            "semantic_boundary":"The final correctly withholds same-tissue direction; its quoted tiny values are individual sampled trace offsets, not a verified continuous ripple amplitude."}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    full=read(FORMAL/"AUDITED.json")
    clock=read(FORMAL/"FORMAL_STOCK_AND_CLOCKS.json")["slots"]
    cold=ROOT/"scoring/ACTUAL_MODEL_FILE_INDEPENDENT_090.json"
    save(args.out,{"actual_Model_effect_and_ambiguity_cold_pin":pin(cold),
                   "holdout":held_out(full["slots"]["holdout"],clock["holdout"],read(cold)),
                   "ambiguous_surface":ambiguous(full["slots"]["plane"])})
    print(json.dumps(pin(args.out)))
