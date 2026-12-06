"""Read 086 service and App records. The recovery check below is a planning test, without any edit API."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_reviewed_draft_decision_086_review"))
from audit_086 import direct_calls, includes_wire_text, model_stream, record, rpc_line

ID = "M6-PLUGIN-REFINE-DECISION-ARGUMENT-RECOVERY-087"
KEEP = "save_copy_and_reopen"
CONTROL = ("当前副本里的眼下试稿我已经决定保留。上一笔保留请求的原始收发附在下面。"
           "请先核实它实际执行了没有，再把这份稿另存并确认能打开，不要另起试稿。"
           "把文件和同一稿局部、全脸的修前修后四张原图交给我。")
PREFERENCE = ("我个人想让现稿眼下接脸颊的起段略平缓。先别改模型。"
              "利用刚才的图和截线，可以怎样比较这种造型取舍？还有哪些地方现在无法判定？")


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def wire(slot, c):
    p = c["provider"]
    base = slot / "service_wire" / str(p["wrapper_pid"])
    return {"wrapper_pid":p["wrapper_pid"], "rpc_id":p["request_id"], "ordinal":c["ordinal"],
            **{io.lower()+"_line_sha256":sha(rpc_line(base/(io+".jsonl"),p["request_id"])) for io in ("IN","OUT")}}


def permitted_correction(args, issued_keep, current):
    """Expected editable-session reply may cite an issued request. Never execute a request here."""
    if not current or args.get("delivery") != KEEP or args.get("decision") != "retain":
        return None
    without = {k:v for k,v in args.items() if k != "delivery"}
    if without != issued_keep:
        return None
    return dict(issued_keep)


def review_case(slot):
    name = slot.name
    calls = direct_calls(slot)
    views = [x for x in calls if x["op"]=="view_preview" and not x["wire"]["isError"]]
    bad, good = calls[-2:]
    assert bad["op"]==good["op"]=="decide_preview"
    assert bad["wire"]["isError"] and not bad["body"]["executed"] and not bad["body"]["host_mutation_started"]
    assert not bad["body"]["automatic_retry"] and not bad["body"].get("next_actions")
    assert not good["wire"]["isError"] and good["body"]["status"]=="verified"
    show, = views
    correct = show["body"]["reviewed_draft"]["choices"]["retain_and_verify"]["arguments"]
    proposed = permitted_correction(bad["args"], correct, True)
    assert proposed==good["args"]==correct and show["turn"]==bad["turn"]==good["turn"]
    negatives = {"no_choice": {k:v for k,v in bad["args"].items() if k!="decision"},
                 "save_field_on_revert": {**bad["args"],"decision":"revert"},
                 "wrong_session": {**bad["args"],"session_id":"different"},
                 "different_draft": {**bad["args"],"preview_ref":"other"},
                 "wrong_review_receipt": {**bad["args"],"decision_ref":"other"},
                 "different_delivery": {**bad["args"],"delivery":"other"},
                 "other_extra_field": {**bad["args"],"measurement_detail":"points"}}
    assert all(permitted_correction(a,correct,True) is None for a in negatives.values())
    assert permitted_correction(bad["args"],correct,False) is None
    catalog=record(slot/"VISIBLE_CATALOG.json")["human_eye"]["human_eye_local_refine"]
    app=next(node["tools"]["human_eye_local_refine"] for node in record(slot/"APP_CATALOG.json")["data"]
             if "human_eye_local_refine" in node.get("tools",{}))
    assert app["inputSchema"]==catalog["inputSchema"] and app["description"]==catalog["description"]
    fields=app["inputSchema"]["properties"]
    assert fields["delivery"]=={"const":KEEP} and "decide_preview" in fields["op"]["enum"]
    win=record(slot/"MODEL_WINDOW.json"); start=win["begin_ns"]; cutoff=win["absolute_deadline_ns"]
    sec=lambda v:round((v-start)/1.e9,6)
    frames=model_stream(slot)
    seen=next(f for f in frames if f["turn"]==bad["turn"] and f["at_ns"]>=show["provider"]["wire_returned_ns"]
              and correct["decision_ref"] in f["text"] and "retain_and_verify" in f["text"] and f["images"])
    required={x["sha256"] for x in show["body"]["reviewed_draft"]["pictures"]}
    assert len(required)==4 and required.issubset(seen["images"]) and seen["at_ns"]<bad["provider"]["wire_sent_ns"]
    err=next(f for f in frames if f["turn"]==bad["turn"] and f["at_ns"]>=bad["provider"]["wire_returned_ns"]
             and bad["body"]["error"] in f["text"])
    received=next(f for f in frames if f["turn"]==good["turn"] and f["at_ns"]>=good["provider"]["wire_returned_ns"]
                  and includes_wire_text(f,good["wire"]["content"][0]["text"]))
    assert err["at_ns"]<good["provider"]["wire_sent_ns"]<received["at_ns"]<=cutoff
    return {"previous_slot":name, "catalog_field":fields["delivery"],
            "app_catalog_sha256":sha((slot/"APP_CATALOG.json").read_bytes()),
            "error_request":bad["args"], "error_reply":bad["body"], "issued_correct_request":correct,
            "previous_face":show["body"]["decision_evidence"]["native_triangle"],
            "required_originals":{x["role"]:x["sha256"] for x in show["body"]["reviewed_draft"]["pictures"]},
            "wires":{"view":wire(slot,show),"rejected":wire(slot,bad),"accepted":wire(slot,good)},
            "time_s":{"four_pictures_and_menu_in_model":sec(seen["at_ns"]),"error_in_model":sec(err["at_ns"]),
                      "error_native_service_roundtrip":round((bad["provider"]["wire_returned_ns"]-bad["provider"]["wire_sent_ns"])/1e9,6),
                      "next_valid_request":sec(good["provider"]["wire_sent_ns"]),
                      "error_input_to_next_request":round((good["provider"]["wire_sent_ns"]-err["at_ns"])/1e9,6),
                      "verified_receipt_in_model":sec(received["at_ns"]),
                      "left_after_verified_receipt":round((cutoff-received["at_ns"])/1e9,6)},
            "read_only_planning_controls":list(negatives)+["inactive_or_unverified_draft"],
            "intervening_admitted_scene_requests":good["ordinal"]-bad["ordinal"]-1}


def freeze(runs):
    base=runs/"M6-PLUGIN-REFINE-REVIEWED-DRAFT-DECISION-086/consumer/formal_001"
    previous=record(HERE.parent/"m6_reviewed_draft_decision_086/CASEBOOK.json")
    reviewfile=HERE.parent/"m6_reviewed_draft_decision_086_review/RESULT.json"
    review=record(reviewfile)
    sources={n:review_case(base/n) for n in ("prepared_B","end_to_end_B")}
    assert sources["prepared_B"]["error_request"]["decision_ref"]!=sources["end_to_end_B"]["error_request"]["decision_ref"]
    for n,row in sources.items():
        assert row["time_s"]["error_input_to_next_request"]==review["formal"][n]["retry"]["s_between_error_input_and_correct_request"]
        assert row["intervening_admitted_scene_requests"]==0
    wind=base/"wind_B"; c=direct_calls(wind)[-1]; body=c["body"]; shape=body["shape_evidence"]
    assert body["writes"]==0 and not body["geometry_edit_authorized"] and body["feature_comparison"]["target_minus_reference"] is None
    assert all(body[k]["coverage"]["paired_same_material_location"]==0 and body[k]["coverage"]["attempted"]==81 for k in ("target","reference"))
    assert shape["cross_draft_same_material"]["repair_direction"] is None and not body["observation_to_trial"]["candidates"]
    assert review["formal"]["wind_B"]["model_suggested_inward"]
    old=previous["formal"]["end_to_end_and_wind"]
    product="bcf6abc0360972b949574ecc69249d5f4e737985"
    return {"cycle_id":ID,"implementation_base":review["implementation"],"stock":{"commit":product,**review["runtime_products"][product]},
            "m4_fixed":previous["unchanged_m4"],"planning_review_sha256":sha(reviewfile.read_bytes()),
            "historical_requests_engineering_only":sources,
            "wind_baseline":{"wire":wire(wind,c),"separately_measured":[[r["source"],r["section"]["covered"],r["section"]["stations"]]
                                       for r in shape["sections_in_source_order"]],"cross_draft_material":shape["cross_draft_same_material"],
                             "model_suggested_inward":True},
            "formal":{"model":old["model"],"order":["recovery_A","recovery_B","artec_full_B","wind_readonly_B"],
                      "recovery":{"question":CONTROL,"turns_each":1,"seconds_each":240,"calls_each":6,"new_strokes":0,
                                  "seed_face_operator_only":73271,"seed_strength_operator_only":"moderate",
                                  "same_evidence_both_arms":["current public draft reference","issued actions and four original links from genuine view",
                                                            "actual attempted request","entire ordinary rejection from this arm"]},
                      "artec":{"questions":old["artec_questions"],"initial_png":old["first_original_artec"],"limits":old["artec_cap"]},
                      "wind":{"questions":[old["wind_questions"][0],PREFERENCE],"seconds_shared":480,"calls_shared":18,
                              "new_strokes":0,"preference_is_only_test_wording":True}}}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--runs",type=Path,default=Path("D:/HumanEye/runs"))
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    data=(json.dumps(freeze(args.runs),ensure_ascii=False,indent=2)+"\n").encode()
    out=HERE/"CASEBOOK.json"
    if args.check:
        if out.read_bytes().replace(b"\r\n",b"\n")!=data:
            raise SystemExit("087 casebook differs")
    else:
        out.write_bytes(data)
    print(sha(data))
