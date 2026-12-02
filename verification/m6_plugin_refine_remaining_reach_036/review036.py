"""Compare the ordinary paired requests, native work, and actual output of 036."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np

from run036 import FREEZE, ROOT, TIMED, checked, need, pin, put, read


FAMILIES=("face","richie")
A=ROOT/"engineering/ordinary_stock_001"
B=ROOT/"engineering/ordinary_candidate_001"


def normal_reply(leaf, label):
    return read(leaf/(label+".json"))["result"]


def exact_native(first, second):
    with np.load(first,allow_pickle=False) as a, np.load(second,allow_pickle=False) as b:
        return (set(a.files)==set(b.files) and all(
            a[key].shape==b[key].shape and a[key].dtype==b[key].dtype and
            a[key].tobytes()==b[key].tobytes() for key in a.files))


def get_fields(packet, field):
    if isinstance(packet, dict):
        for key, value in packet.items():
            if key == field:
                yield value
            yield from get_fields(value, field)
    elif isinstance(packet, list):
        for item in packet:
            yield from get_fields(item, field)


def request_work(leaf):
    audit = [line for line in (leaf/"LIVE_AUDIT.jsonl").read_text(encoding="utf-8").splitlines() if line]
    import json
    values = [json.loads(line) for line in audit]
    spans = Counter(span["name"] for row in values for span in row.get("trace",{}).get("spans",[])
                    if "name" in span)
    return {"operations": dict(Counter(row.get("trace",{}).get("operation","event/"+row["event"]) for row in values)),
            "spans":dict(spans),
            "actual_observe_source_region":sum(row["event"]=="observe" and
                         row.get("observation_mode")=="source_region" for row in values)}


def wire(leaf, label):
    reply=read(leaf/(label+".json"))
    clock=reply["clock"]
    return {"wall_ns":clock["received_ns"]-clock["start_ns"],"rx_bytes":clock["rx_bytes"],
            "tx_bytes":clock["tx_bytes"],"reply":pin(leaf/(label+".json"))}


def vision(leaf):
    out=read(leaf/"COMPLETE.json")
    return {name:value["file"]["sha256"] for name,value in out["images"].items()}


def actual_pair(family, cap):
    left,right=(root/(family+"_open") for root in (A,B))
    need(all(read(leaf/"RESULT.json")["status"]=="saved_verified" for leaf in (left,right)),
         "A/B did not return two genuine independently reopened files")
    checks={}
    stages={label:{arm:wire(leaf,label) for arm,leaf in (("A",left),("B",right))}
            for label in TIMED+("COMPLETE_WIRE","SELECTED_AND_SAVED","PRODUCT_VERIFY_REOPEN")}
    measured_a, measured_b=([normal_reply(leaf,label) for label in TIMED] for leaf in (left,right))
    checks["actual_native_all_three_states_equal"]=all(exact_native(left/(mark+"_ARRAYS.npz"),right/(mark+"_ARRAYS.npz"))
          for mark in ("ORIGINAL_NATIVE","SELECTED_MEDIUM","ACTUAL_TRIAL"))
    checks["ordinary_view_same_image_bytes"]=vision(left)==vision(right)
    detection_a, detection_b=(item[-1]["transition_detection"] for item in (measured_a,measured_b))
    stable=("motion","inspection_counts","residual_counts","center","thresholds_mm","coordinate_checks","points")
    checks["native_observed_point_details_equal"]=all(detection_a[key]==detection_b[key] for key in stable)
    checks["same_required_request_work"]=request_work(left)==request_work(right)
    checks["no_extra_source_region_requests"]=request_work(left)["actual_observe_source_region"]==1
    checks["actual_solver_invocations_equal"]=all(len(list(get_fields(left_body,"solve_wall_ns")))==
          len(list(get_fields(right_body,"solve_wall_ns"))) for left_body,right_body in zip(measured_a,measured_b,strict=True))
    checks["no_more_exact_native_rays"]=all(
        [(side,row["rays"],row["exact_triangle_tests"]) for side,row in ld.items() if row is not None]==
        [(side,row["rays"],row["exact_triangle_tests"]) for side,row in rd.items() if row is not None]
        for l,r in zip(measured_a,measured_b,strict=True)
        for ld,rd in [(l.get("transition_detection",{}).get("point_visibility_work",{}),
                        r.get("transition_detection",{}).get("point_visibility_work",{}))])
    clocks={arm:sum(stages[label][arm]["wall_ns"] for label in TIMED) for arm in ("A","B")}
    checks["latency_gate"]=clocks["B"]-clocks["A"]<=max(cap["matched_absolute_overhead_cap_ns"],
                                                    clocks["A"]*cap["matched_relative_overhead_cap"])
    observed_growth={label:stages[label]["B"]["rx_bytes"]-stages[label]["A"]["rx_bytes"] for label in TIMED}
    checks["matched_reply_bytes_gate"]=max(observed_growth.values())<=cap["max_additional_utf8_structured_reply_bytes"]
    proofs=[list(get_fields(item,"remaining_reach")) for item in measured_b]
    return {"case":family,"checks":checks,"stages":stages,"normal_window_ns":clocks,"byte_growth":observed_growth,
            "product_work":{"A":request_work(left),"B":request_work(right)},
            "trial_center":detection_b["center"],"trial_counts":detection_b["residual_counts"],
            "point_comparability":detection_b["inspection_counts"],"new_read_only_blocks":dict(zip(TIMED,proofs,strict=True)),
            "complete_windows":{arm:read(leaf/"RESULT.json")["wall_ns"] for arm,leaf in (("A",left),("B",right))},
            "reopens":{arm:pin(leaf/"PRODUCT_REOPEN.json") for arm,leaf in (("A",left),("B",right))}}


def attempted_proofs():
    result={}
    for family in FAMILIES:
        pair={}
        for arm,root in (("A",A),("B",B)):
            leaf=root/(family+"_fixed_on_trial_ray")
            outcome=read(leaf/"RESULT.json")
            stage=read(checked(outcome["stage"]))
            body=normal_reply(leaf,"ACTUAL_TRANSITION_PREVIEW")
            work=read(leaf/"NATIVE_WRITE_MONITOR.json")
            cert=all(answer["isError"] or answer["body"].get("status")=="unknown"
                         for answer in stage["rejected_replays"].values())
            pair[arm]={"exactly_restored":outcome["status"]=="postwrite_restored" and
                      exact_native(leaf/"SELECTED_MEDIUM_ARRAYS.npz",leaf/"RETURNED_NATIVE_ARRAYS.npz"),
                      "correctly_forbidden":cert and not list((leaf/"delivery").glob("*.blend")),
                      "no_success_from_rejection":(body["transition"]["status"]=="unchanged"
                           and not body["transition"].get("writable_vertices") and not body.get("transition_detection")),
                      "scope_trials":[work["before_attempts"],work["after_attempts"]],
                      "retained_actual_blocks":list(get_fields(normal_reply(leaf,"READ_RETAINED_MEDIUM"),"remaining_reach")),
                      "reply_blocks":list(get_fields(body,"remaining_reach")),
                      "reused_current_receipt":pin(leaf/"READ_RETAINED_MEDIUM.json"),"receipt":outcome["stage"]}
        result[family]=pair
    return result


if __name__=="__main__":
    out=ROOT/"scoring"/"evidence_001"
    out.mkdir(exist_ok=False,parents=True)
    cost=read(FREEZE)["cost"]
    cases={name:actual_pair(name,cost) for name in FAMILIES}
    rollover=attempted_proofs()
    put(out/"RESULT.json",{"normal":cases,"rollbacks":rollover,"freeze":pin(FREEZE),"models":0})
    for name,values in cases.items():
        print(name,values["checks"],{k:round(v/1e9,3) for k,v in values["normal_window_ns"].items()},
              values["byte_growth"])
