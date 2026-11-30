"""Export blind streaming packets, then join sealed judgments to real App evidence."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from statistics import median
from time import sleep

from run020 import RUNTIME, check, need, pin, read, save
import blind018 as blind
import trace018 as trace

FORMAL = RUNTIME / "formal_001"
PUBLIC = RUNTIME / "blind_review"
KEYS = RUNTIME / "blind_mapping"
READERS = RUNTIME / "blind_review_marks"
JUDGMENTS = RUNTIME / "adjudication_items"
blind.FORMAL, blind.PUBLIC, blind.PRIVATE = FORMAL, PUBLIC, KEYS


def export():
    PUBLIC.mkdir(parents=True, exist_ok=True)
    seed = blind.create_seed()
    pending = []
    for status in FORMAL.glob("s??_STATUS.json"):
        try:
            slot = read(status)
        except ValueError:
            continue  # The runner may still be writing the receipt.
        if "receipt" not in slot:
            continue
        receipt = read(check(slot["receipt"]))
        for turnfile in receipt["turns"]:
            path = check(turnfile)
            turn = read(path)
            if turn["posted_ns"] is not None:
                packet, binding = blind.entry(slot["id"], 1, turn, path, seed, None)
                pending.append((PUBLIC / (packet["id"] + ".json"), packet, binding))
    for path, packet, binding in sorted(pending):
        if blind.mark_before_publish(path, packet, binding):
            print(path.stem, flush=True)


def make_trace(independent):
    formal = read(FORMAL / "RESULT.json")
    spec = read(check(formal["plan"]))
    wire = read(independent)
    need(wire["status"] == "pass", "Independent real wire and byte-order account required")
    verified = {item["id"]: item for item in wire["slots"]}
    slot_by_id = {item["id"]: item for item in spec["slots"]}
    rows = []
    for actual in formal["slots"]:
        source = slot_by_id[actual["id"]]
        role = spec["condition_by_case_private"][source["case"]]
        row = {**actual, "pair": source["pair"], "family": source["family"],
               "condition": role, "order": source["order"], "question": source["goal"]}
        if "receipt" in actual:
            path = check(actual["receipt"])
            current = read(path)
            row.update(wall_s=(current["ended_ns"] - current["began_ns"]) / 1e9,
                       close={n: current.get(n) for n in ("app_close", "gui_close")},
                       budget=current.get("budget"))
            if current["turns"]:
                turn_path, = (check(ref) for ref in current["turns"])
                turn = read(turn_path)
                if turn["posted_ns"] is not None:
                    detail, = trace.measurements([turn], role, current["ended_ns"])
                    attempt, = [a for a in verified[row["id"]]["attempts"] if a["receipt"] == actual["receipt"]]
                    raw_turn, = attempt["turns"]
                    posted = detail["posted_ns"]
                    need(posted == raw_turn["post_ns"], "Independent App time association changed")
                    # Determine the exact displayed object order from App completion events.
                    blocks = []
                    for call in turn["tools"]:
                        for part in (call["item"].get("result") or {}).get("content", []):
                            if part.get("type") == "text" and '"status":"organized_observation"' in part["text"]:
                                body = json.loads(part["text"])
                                if body.get("status") == "organized_observation":
                                    blocks.append((call["closed_ns"], call["item"]["id"], tuple(body)))
                    blocks.sort()
                    first = blocks[0] if blocks else None
                    row.update(trace=detail, first_integrated_s=(first[0] - posted) / 1e9 if first else None,
                               first_integrated_call=first[1] if first else None,
                               summary_at_front=first[2][:3] == ("status", "intent", "decision_evidence") if first else None,
                               raw_terminal=raw_turn["raw_terminal"], wire_turn=raw_turn,
                               host_metadata=turn["host_metadata"])
                    detail.update(usage=raw_turn["usage"]["scoped_delta"],
                                  terminal_s=(raw_turn["terminal_ns"] - posted) / 1e9 if raw_turn["terminal_ns"] else None)
        rows.append(row)
    out = {"slots": rows, "session_count": formal["first_sessions"], "independent_app_wire": pin(independent),
           "formal_result": pin(FORMAL / "RESULT.json"), "batch_wall_s": formal["wall_ns"] / 1e9}
    save(FORMAL / "TRACE.json", out)


def visible(packet, marker):
    if marker is None:
        return None
    n = marker["row"]
    events = packet["events"]
    need(type(n) is int and 1 <= n <= len(events), "Absent stream marker")
    target = events[n-1]
    chunks = []
    for event in events[:n]:
        if event["message"] == target["message"]:
            if event["kind"] == "completed":
                chunks = [event["text"]]
            else:
                chunks.append(event["text"])
    need(marker["quote"] and marker["quote"] in "".join(chunks), "Marked words not yet visible")
    return target["elapsed_ms"] / 1000


def basis(analysis, when):
    if when is None:
        return []
    time = analysis["posted_ns"] + round(when * 1e9)
    return [{"call": call["id"], "sections": [atom["evidence"] for atom in call["facts"]],
             "time_s": (call["reply_visible_ns"] - analysis["posted_ns"]) / 1e9}
            for call in analysis["calls"] if call["reply_visible_ns"] <= time and call["facts"]]


def first_label(row):
    if row.get("first_full_grounded"):
        return "full"
    if row.get("mixed_first_omission"):
        return "omission"
    return "other"


def pair_result(group, rows):
    slots = {r["id"]: r for r in rows}
    ordered = [slots[slot_id] for slot_id in group["slot_ids"]]
    need(len(ordered) == 2 and "".join(r["arm"] for r in ordered) == group["run_order"]
         and all(r["pair"] == group["pair"] and r["case"] == group["case"] and r["family"] == group["family"]
                 for r in ordered), "Frozen pair membership changed")
    a, b = sorted(ordered, key=lambda r: r["arm"])
    equal = all(r.get("final_grounded") and r.get("complete_s") is not None for r in (a,b))
    wording_issues = [r["id"] for r in (a, b) if r.get("numerical_wording_issue")]
    def delta(field, predicate=True):
        return (b[field] - a[field] if predicate and a.get(field) is not None and b.get(field) is not None
                else None)
    return {"pair": group["pair"], "A": a["id"], "B": b["id"], "order": group["run_order"],
            "family": a["family"], "condition": a["condition"], "first_A": first_label(a), "first_B": first_label(b),
            "quality_matched": bool(equal), "strict_quality_matched": bool(equal) and not wording_issues,
            "numerical_wording_issue_slots": wording_issues, "complete_B_minus_A_s": delta("complete_s", equal),
            "first_decision_B_minus_A_s": delta("first_decision_s"),
            "layers_B_minus_A_s": delta("full_layers_s"), "final_B_minus_A_s": delta("final_s", equal)}


def summarize(rows, pairs):
    details = {}
    controls = {k: 0 for k in ("wrong_operation", "single_factor_overclaim", "normal_false_adjust", "hidden_false_certainty")}
    for pair in pairs:
        if pair["condition"] == "mixed":
            continue
        a,b = (next(item for item in rows if item["id"] == pair[arm]) for arm in "AB")
        for key in controls:
            controls[key] += bool(b.get(key) and a.get(key) is not None and not a.get(key))
    for family in sorted({r["family"] for r in rows}):
        own = [p for p in pairs if p["family"] == family]
        mixed = [p for p in own if p["condition"] == "mixed"]
        d = [p["complete_B_minus_A_s"] for p in own if p["complete_B_minus_A_s"] is not None]
        lanes = {}
        for arm in "AB":
            records = [x for x in rows if x["family"] == family and x["arm"] == arm]
            lanes[arm] = {k:sum(bool(r.get(k)) for r in records) for k in
                          ("first_full_grounded","final_grounded","mixed_first_omission","wrong_operation",
                           "single_factor_overclaim","normal_false_adjust","hidden_false_certainty")}
        details[family] = {"omission_to_full": sum(p["first_A"] == "omission" and p["first_B"] == "full" for p in mixed),
                           "full_to_omission": sum(p["first_A"] == "full" and p["first_B"] == "omission" for p in mixed),
                           "equally_complete_pairs": len(d), "earlier_complete_B": sum(x<0 for x in d),
                           "median_complete_B_minus_A_s": median(d) if d else None, **lanes}
    passed = all(v["omission_to_full"] > v["full_to_omission"] for v in details.values()) and not any(controls.values())
    return {"by_family": details, "new_control_errors": controls, "mixed_first_decision_gate": passed}


def score():
    source = read(FORMAL / "TRACE.json")
    formal = read(check(source["formal_result"]))
    groups = read(check(formal["plan"]))["groups"]
    slots = {r["id"]: r for r in source["slots"]}
    packets = {p.stem: read(p) for p in PUBLIC.glob("r*.json")}
    decisions = {p.stem: read(p) for p in JUDGMENTS.glob("r*.json")}
    need(set(packets) == set(decisions) and len(packets) == formal["first_sessions"], "Blind denominator changed")
    for uid, packet in packets.items():
        binding = read(KEYS / (uid + ".json"))
        row = slots[binding["slot"]]
        analysis = row["trace"]
        notes = decisions[uid]
        need(notes["id"] == uid, "Wrong blind judgment")
        readers = [READERS / f"reader_0{i}" / (uid + ".json") for i in (1,2)]
        need(all(read(path)["id"] == uid for path in readers), "Missing independent marks")
        times = {key + "_s": visible(packet, notes.get(key)) for key in ("first_decision", "full_layers", "complete")}
        if notes["first_full_grounded"]:
            need(times["first_decision_s"] is not None
                 and trace.REQUIRED[row["condition"]] <= {key for call in basis(analysis, times["first_decision_s"])
                                                          for key in call["sections"]}, "First full claim lacks real evidence")
        if times["complete_s"] is not None:
            need(trace.REQUIRED[row["condition"]] <= {key for call in basis(analysis, times["complete_s"])
                                                      for key in call["sections"]}, "Complete prose lacks real early evidence")
        if notes["final_grounded"]:
            need(times["complete_s"] is not None and analysis["final_s"] is not None, "Grounded final lacks actual final")
        delta = (times["full_layers_s"] - times["first_decision_s"] if times["full_layers_s"] is not None
                 and times["first_decision_s"] is not None else None)
        row.update(**{k: v for k, v in notes.items() if k != "id"}, **times,
                   final_s=analysis["final_s"], first_to_full_layers_s=delta,
                   blind_id=uid, independent_marks=[pin(p) for p in readers],
                   evidence_at_marks={key: basis(analysis, stamp) for key,stamp in times.items()})
    rows = list(slots.values())
    pairs = [pair_result(group, rows) for group in groups]
    save(FORMAL / "SCORED.json", {"trace": pin(FORMAL / "TRACE.json"), "slots": rows, "pairs": pairs, **summarize(rows, pairs)})
    fields = ("id","pair","family","condition","arm","order","status","observed_turn_submissions","first_tool_s",
              "first_integrated_s","summary_at_front","first_decision_s","full_layers_s","first_to_full_layers_s",
              "layer_timing_relation","complete_s","final_s","raw_terminal","first_full_grounded","final_grounded",
              "mixed_first_omission","wrong_operation","single_factor_overclaim","normal_false_adjust","hidden_false_certainty",
              "actual_tool_attempts","actual_tool_replies","text_bytes","png_count","png_bytes","inputTokens",
              "cachedInputTokens","outputTokens","wall_s")
    with (FORMAL / "CELL_TIMELINE.csv").open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            analysis = row.get("trace", {})
            writer.writerow({**row, **analysis, **(analysis.get("usage") or {})})
    with (FORMAL / "PAIR_TIMELINE.csv").open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(pairs[0]))
        writer.writeheader()
        writer.writerows(pairs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("watch", "export", "trace", "score"))
    cli.add_argument("--independent", type=Path)
    options = cli.parse_args()
    if options.stage in ("watch","export"):
        while options.stage == "watch" and not (FORMAL / "RESULT.json").exists():
            export()
            sleep(8)
        export()
    elif options.stage == "trace":
        make_trace(options.independent)
    else:
        score()
