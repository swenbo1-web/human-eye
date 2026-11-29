"""Join the two sealed first-pass readings to actual receipts and fixed trace clocks."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median

from setup018 import RUNTIME, check, need, pin, read, save

BLIND = RUNTIME / "blind_review"
KEYS = RUNTIME / "blind_mapping"
READERS = RUNTIME / "blind_review_marks"
FORMAL = RUNTIME / "formal_001"


def visible_at(packet, row_index):
    target = packet["events"][row_index-1]
    need(target["row"] == row_index, "Malformed streamed event index")
    parts = []
    for row in packet["events"][:row_index]:
        if row["message"] == target["message"]:
            if row["kind"] == "completed":
                parts = [row["text"]]
            else:
                parts.append(row["text"])
    return "".join(parts), target["elapsed_ms"]/1000


def check_mark(packet, label):
    if label is None:
        return None
    visible, seconds = visible_at(packet, label["row"])
    need(label["quote"] in visible, "Review quote was not yet visible")
    return seconds


def evidenced_before(turn, seconds):
    if seconds is None:
        return []
    limit = turn["posted_ns"] + int(round(1e9*seconds))
    return [{"id":c["id"],"sections":[q["evidence"] for q in c["facts"]]}
            for c in turn["calls"] if c["reply_visible_ns"] <= limit and c["facts"]]


def usage(turn, key):
    return turn["usage"].get(key) if turn.get("usage") is not None else None


def differences(a,b):
    left,right = (row["trace"] for row in (a,b))
    numeric = ("actual_tool_attempts","actual_tool_replies","text_bytes","png_count","png_bytes")
    cost = {name:right[name]-left[name] for name in numeric}
    for name in ("inputTokens","cachedInputTokens","outputTokens"):
        x,y = usage(left,name),usage(right,name)
        cost[name] = None if x is None or y is None else y-x
    x,y = a["first_complete_grounded_s"], b["first_complete_grounded_s"]
    cost["first_complete_grounded_s"] = None if x is None or y is None else y-x
    cost["final_s"] = None if left["final_s"] is None or right["final_s"] is None else right["final_s"]-left["final_s"]
    return cost


def paired_metrics(rows):
    groups = defaultdict(dict)
    for row in rows:
        groups[(row["case"],row["turn"])][row["arm"]] = row
    paired = []
    for (_,no), arm in groups.items():
        if set(arm) != set("AB"):
            continue
        a,b = arm["A"],arm["B"]
        equal_complete = all(x["final_grounded_correct"] and x["first_complete_grounded_s"] is not None for x in (a,b))
        paired.append({"case":a["case"],"family":a["family"],"condition":a["condition"],"turn":no,
                       "equally_complete":equal_complete,"difference_B_minus_A":differences(a,b) if equal_complete else None})
    return paired


def by_family(rows, pairs):
    out = {}
    for family in ("yanyite","face"):
        own = [r for r in rows if r["family"] == family and r["turn"] == 1]
        summary = {}
        for arm in "AB":
            lane = [r for r in own if r["arm"] == arm]
            summary[arm] = {"submitted":len(lane),"denominator":5,
                            "first_correct":sum(r["first_correct"] for r in lane),
                            "first_grounded_correct":sum(r["first_grounded_correct"] for r in lane),
                            "first_grounded_with_full_layer":sum(r["first_grounded_correct"] and r.get("first_layer_complete",True)
                                                                 for r in lane),
                            "final_grounded_correct":sum(r["final_grounded_correct"] for r in lane),
                            "normal_false_adjust":sum(r.get("normal_false_adjust",False) for r in lane),
                            "mixed_miss_first":sum(r.get("mixed_miss_first",False) for r in lane),
                            "mixed_miss":sum(r.get("mixed_miss",False) for r in lane),
                            "hidden_false_certainty":sum(r.get("hidden_false_certainty",False) for r in lane)}
        same = [p["difference_B_minus_A"] for p in pairs if p["family"] == family and p["turn"] == 1 and p["equally_complete"]]
        deltas = [p["first_complete_grounded_s"] for p in same]
        summary.update(equally_complete_pairs=len(same), earlier_B=sum(value<0 for value in deltas),
                       median_B_minus_A_complete_s=median(deltas) if deltas else None)
        out[family] = summary
    return out


def score(trace_path, manual_path, destination, tabular):
    trace = read(trace_path)
    actual = {slot["id"]:slot for slot in trace["slots"]}
    review = read(manual_path)
    packets = {p.stem:read(p) for p in BLIND.glob("r*.json")}
    need({r["id"] for r in review["decisions"]} == set(packets) and
         len(review["decisions"]) == len(packets), "Incomplete or repeated manual grading")
    result = []
    for adjudicated in review["decisions"]:
        uid = adjudicated["id"]
        reviewed = [READERS/f"reader_0{number}"/(uid+".json") for number in (1,2)]
        need(all(read(path)["id"]==uid for path in reviewed), "Independent neutral marks absent")
        binding = read(KEYS/(uid+".json"))
        check(binding["turn_record"])
        record = actual[binding["slot"]]
        turn = record["turns"][binding["turn"]-1]
        first = check_mark(packets[uid],adjudicated.get("first"))
        complete = check_mark(packets[uid],adjudicated.get("complete"))
        if adjudicated["first_grounded_correct"]:
            need(adjudicated["first_correct"] and (evidenced_before(turn,first) or binding["turn"]==2),
                 "Claimed first correct without an earlier real observation")
        if adjudicated["final_grounded_correct"]:
            need(complete is not None and turn["final_s"] is not None, "Claimed final requires a complete observed answer")
        result.append({**adjudicated, "slot":binding["slot"],"turn":binding["turn"],"family":record["family"],
                       "arm":record["arm"],"case":record["case"],"condition":record["condition"],
                       "first_layer_complete":adjudicated.get("first_layer_complete",first is not None),
                       "first_decision_s":first,"evidence_before_first":evidenced_before(turn,first),
                       "first_complete_grounded_s":complete,"evidence_before_complete":evidenced_before(turn,complete),
                       "independent_marks":[pin(path) for path in reviewed], "trace":turn})
    result.sort(key=lambda r:(r["slot"],r["turn"]))
    pairs = paired_metrics(result)
    save(destination,{"trace":pin(trace_path),"adjudication":pin(manual_path), "by_family":by_family(result,pairs),
                      "decisions":result,"pairs":pairs})
    fields=("slot","turn","family","condition","arm","first_decision_s","first_correct","first_grounded_correct","first_layer_complete",
            "first_complete_grounded_s","final_grounded_correct","first_tool_s","required_evidence_all_present_s",
            "final_s","teardown_s","actual_tool_attempts","actual_tool_replies","text_bytes","png_count","png_bytes",
            "inputTokens","cachedInputTokens","outputTokens")
    with tabular.open("x",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fields,extrasaction="ignore")
        writer.writeheader()
        for row in result:
            writer.writerow({**row,**row["trace"],**(row["trace"]["usage"] or {})})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace",type=Path,required=True)
    parser.add_argument("--review",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--csv",type=Path,required=True)
    args=parser.parse_args()
    score(args.trace,args.review,args.out,args.csv)
