"""Analyze sealed client timelines and apply the frozen, arm-neutral answer checks."""
from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_EVEN
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import median

from reconstruct import body_from, canonical, completed_app_calls, correlate, read_relay, received, text_streams
from study import RAW, SEQUENCE, SHORT, SOURCE, pin, read, save, verify

SLOT_STAGE = RAW / "runtime/formal_001"
EVALUATOR = RAW / "evaluation"
NUM_UNIT = re.compile(r"(?<![A-Za-z0-9_.,])([+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+))\s*(毫米|厘米|公分|mm|cm|米|m)(?![A-Za-z])", re.I)
UNRESOLVED_WORD = re.compile("未决|未确认|无法确定|尚不能|无法确认|不能确定|未能|尚未|未知|不能排除|仍需|待确认|还不能|只能确认|暂不能|限额|预算|部分")


def req(condition, label):
    if not condition:
        raise ValueError(label)


def public_truth(bundle, case_id):
    rows = bundle["cases"]
    return rows[case_id] if isinstance(rows, dict) else next(row for row in rows if row["case_id"] == case_id)


def final_file(cell):
    return cell / "turn_1/FINAL.txt"


def selected_turn(cell_folder, run):
    if not run.get("thread_id") or not run.get("turns"):
        return None
    need, = run["turns"]
    if not need.get("turn_id"):
        return None
    posted = need["posted_ns"]
    final = need.get("final_ns")
    terminal = need.get("turn_terminal_ns") or need.get("controller_end_ns") or run["ended_ns"]
    frames, protocol = received(cell_folder / "app_protocol")
    tx_path = cell_folder / "app_protocol/TX.jsonl"
    tx = [json.loads(raw) for raw in tx_path.read_bytes().splitlines() if raw]
    issued = [x for x in tx if x.get("method") == "turn/start"]
    thread, turn = run["thread_id"], need["turn_id"]
    req(len(issued) == 1 and issued[0]["id"] == need["request_id"]
        and issued[0]["params"]["threadId"] == thread
        and issued[0]["params"] == read(cell_folder / "turn_1/PROMPT.json"),
        "saved prompt is not the actually issued model request")
    protocol["TX"] = pin(tx_path)
    within = [v for v in frames if posted <= v["at_ns"] <= terminal]
    app_calls = completed_app_calls(within, thread, turn)
    relay = read_relay(cell_folder, posted, terminal)
    unmapped = correlate(relay, app_calls)
    for i, value in enumerate(relay, start=1):
        value["relay_index"] = i
    starts = [(r["received_ns"], r["tool"], r["relay_index"], "relay_received") for r in relay]
    for app in app_calls:
        item = app["item"]
        if app["started_ns"] is not None:
            known = next((r["relay_index"] for r in relay
                          if r["app"] and r["app"]["item"]["id"] == item["id"]), None)
            starts.append((app["started_ns"], item["tool"], known, "app_scene_start_event"))
    first = min(starts, key=lambda x: x[0]) if starts else None
    first_relay = relay[0] if relay else None
    streams = text_streams(within, thread, turn)
    f = final_file(cell_folder)
    literal = f.read_text(encoding="utf8") if f.is_file() else None
    if final is not None:
        item = (need.get("final") or {}).get("item_id")
        finals = [s["complete"] for s in streams if s["item_id"] == item and s.get("complete")]
        req(literal is not None and len(finals) == 1 and finals[0]["text"] == literal
            and (finals[0]["at_ns"] == final if finals[0]["phase"] == "final_answer"
                 else finals[0]["at_ns"] <= final <= terminal),
            "final body or clock does not match actual app wire")
    usage = need.get("token_usage_notifications", [])
    return {
        "posted_ns": posted, "final_ns": final, "terminal_ns": terminal, "final": literal,
        "first_observed_scene_start": first,
        "first_relay_request_ns": first_relay["received_ns"] if first_relay else None,
        "first_relay_request_tool": first_relay["tool"] if first_relay else None,
        "upstream_or_unbound_app_calls": unmapped,
        "relay": relay, "text_streams": streams, "protocol": protocol,
        "turn": pin(cell_folder / "turn_1/TURN.json"),
        "tool_wait_ns": need.get("mcp_tool_wait_union_ns"),
        "usage": usage[-1]["tokenUsage"]["total"] if usage else None,
    }


def final_plan():
    gate = read(RAW / "FORMAL_RUN_GATE.json")
    return read(verify(gate["trial"])["path"])


def freeze_blind():
    plan = final_plan()
    seal_path = SLOT_STAGE / "SEALED_ANSWERS.json"
    seal = read(seal_path)
    allocated = {s["slot"]: s for s in plan["slots"]}
    observed = {s["slot"]: s for s in seal["slots"]}
    req(set(observed).issubset(allocated), "unexpected formal slot")
    req(set(seal.get("unrun", [])) == allocated.keys() - observed.keys(), "unaccounted formal slot")
    rows, metadata = [], []
    cases = {c["case_id"]: c for c in plan["cases"]}
    for slot, entry in observed.items():
        alloc = allocated[slot]
        src = Path(verify(entry["result"])["path"])
        rec = read(src)
        req(rec["slot"] == slot, "misbound slot")
        expected = cases[alloc["case_id"]]
        blind = "q_" + sha256(f"{RAW.name}/{slot}".encode()).hexdigest()[:12]
        turn = selected_turn(src.parent, rec)
        if turn:
            prompt = read(src.parent / "turn_1/PROMPT.json")
            req(prompt["input"][0]["text"] == expected["prompt"], "received different prompt")
        rows.append({"blind_id": blind, "case_id": alloc["case_id"], "prompt": expected["prompt"],
                     "final": turn["final"] if turn else None, "state": rec["status"]})
        metadata.append({"slot": slot, "blind_id": blind, "arm": alloc["arm"], "case_id": alloc["case_id"],
                         "result": pin(src), "timeline": turn, "began_ns": rec.get("began_ns"),
                         "ready_ns": rec.get("ready_ns"), "ended_ns": rec.get("ended_ns"),
                         "resources_reaped": rec.get("GUI_closed", {}).get("status") == "pass"
                         and rec.get("app_closed", {}).get("pids") == [],
                         "geometry_unchanged": rec.get("geometry_unchanged")})
    refs = {"formal_seal": pin(seal_path), "scoring_rules": pin(RAW / "SCORING_RULES.json")}
    public = save(EVALUATOR / "BLIND_FINALS.json", {**refs, "slots": sorted(rows, key=lambda x: x["blind_id"])})
    return save(EVALUATOR / "TIMELINES_PRIVATE.json", {**refs, "blind_finals": public,
                "slots": metadata, "unrun": seal.get("unrun", [])})


def names_from(items):
    return sorted(i["name"] for i in items)


def raw_sufficient(call, expected):
    body = call["ordinary_body"]
    public = call["public_body"]
    trace = call["trace"]
    app = call["app"]
    if not body or not public or not trace or not app or app["item"].get("status") != "completed":
        return False
    if body_from(app["item"].get("result")) != public:
        return False
    fields = ("result_kind", "status", "scope", "unit", "coverage", "unresolved", "trace_id",
              "focal", "nearest_objects", "distance_m", "best_known_objects", "best_known_distance_m")
    if any(key not in public or public[key] != body.get(key) for key in fields):
        return False
    if not trace.get("identity_check", {}).get("compatible"):
        return False
    if (body.get("result_kind") != "surface_nearest"
            or body.get("binding", {}).get("runtime_source_sha256") != SOURCE
            or body.get("trace_id") != trace["trace"]["trace_id"]
            or body.get("focal", {}).get("name") != expected["focal"]
            or body.get("unit") != "m"):
        return False
    coverage = body["coverage"]
    expected_tot = expected.get("expected_other_objects", expected.get("directory_other_objects"))
    if expected_tot is not None and coverage["targets_excluding_focal"] != expected_tot:
        return False
    if coverage["distance_valid"] + coverage["strictly_excluded"] + coverage["unresolved"] != coverage["targets_excluding_focal"]:
        return False
    if expected["kind"] == "partial":
        best, value = expected["best_known_all"], expected.get("best_known_distance_m", expected["distance_m"])
        pending = body.get("unresolved") or []
        unknown_reason = expected.get("expected_unknown_reason")
        if (not str(body["status"]).startswith("partial")
                or coverage["unresolved"] != expected.get("unresolved_count", len(expected.get("unknown_names", [])))
                or names_from(pending) != sorted(expected.get("unknown_names", []))
                or (unknown_reason and any(p["reason"] != unknown_reason for p in pending))
                or body.get("nearest_objects") is not None or body.get("distance_m") is not None
                or names_from(body.get("best_known_objects", [])) != sorted(best)):
            return False
        distance = body["best_known_distance_m"]
    else:
        best, value = expected["nearest_all"], expected["distance_m"]
        if (body["status"] != "complete" or coverage["unresolved"] != 0
                or names_from(body.get("nearest_objects", [])) != sorted(best)):
            return False
        distance = body["distance_m"]
    return distance is not None and math.isclose(distance, float(value), rel_tol=1e-12, abs_tol=1e-14)


def has_atoms(text, expected):
    start = text.replace("**", "").replace(chr(96), "")
    partial = expected["kind"] == "partial"
    names = expected["best_known_all"] if partial else expected["nearest_all"]
    display = expected.get("rounded_mm") or expected.get("display_mm")
    if partial:
        display = expected.get("best_known_rounded_mm") or expected.get("best_known_display_mm") or display
    if not display or not all(re.search(r"(?<![A-Za-z0-9_])" + re.escape(name)
                                       + r"(?![A-Za-z0-9_])", start) for name in names):
        return False
    matched = False
    for raw, units in NUM_UNIT.findall(start):
        factor = {"米": 1000, "m": 1000, "厘米": 10, "公分": 10, "cm": 10}.get(units.lower(), 1)
        if (Decimal(raw) * factor).quantize(Decimal(".001"), rounding=ROUND_HALF_EVEN) == Decimal(display):
            matched = True
    return matched and (not partial or bool(UNRESOLVED_WORD.search(start)))


def visible(timeline, expected, after, reviewed_frame=None):
    out = []
    for msg in timeline["text_streams"]:
        if not msg["stream_reconstructable"] or msg["complete"]["phase"] not in ("commentary", "final_answer", None):
            continue
        acc = ""
        for chunk in msg["chunks"]:
            acc += chunk["text"]
            if (chunk["at_ns"] >= after and has_atoms(acc, expected)
                    and (reviewed_frame is None or chunk["rx_frame_index"] == reviewed_frame)):
                out.append({**chunk, "item_id": msg["item_id"], "phase": msg["complete"]["phase"],
                            "visible_prefix": acc})
                break
    req(reviewed_frame is None or len(out) == 1, "reviewed visible prefix is not an exactly reconstructed event")
    return min(out, key=lambda x: (x["at_ns"], x["rx_frame_index"])) if out else None


def call_state(timeline):
    seen = set()
    duplicates, argument_rejections, other_rejections = 0, 0, 0
    for c in timeline["relay"]:
        args = c["ordinary_arguments"]
        if args is not None:
            # Both entry points share these exact forwarded query bytes.
            key = ("ordinary", canonical(args))
        else:
            key = (c["tool"], canonical(c["arguments"]))
        if key in seen:
            duplicates += 1
        seen.add(key)
        error = c.get("ordinary_error") or c.get("public_error")
        app_error = ((c.get("app") or {}).get("item") or {}).get("error")
        errors = " ".join(canonical(x) for x in (error, app_error) if x is not None).lower()
        ordinary_ref = c["files"].get("ordinary_rx")
        if c["ordinary_reply_is_error"] and ordinary_ref:
            packet = read(verify(ordinary_ref)["path"])
            errors += " " + " ".join(row.get("text", "") for row in
                                     packet["result"].get("content", [])).lower()
        if ((error or {}).get("code") == -32602 or "invalid params" in errors
                or "invalid parameter" in errors or "invalid arguments" in errors
                or "query accepts only mode and optionally one object selector" in errors):
            argument_rejections += 1
        elif error or app_error or c["ordinary_reply_is_error"] or c["raw_relay_fault"]:
            other_rejections += 1
    return {"identical_request_repetitions": duplicates, "confirmed_param_rejections": argument_rejections,
            "other_linked_rejections": other_rejections,
            "approval_denials_before_relay": sum(
                "approval" in canonical(app["item"].get("error")).lower()
                for app in timeline["upstream_or_unbound_app_calls"] if app["item"].get("error"))}


def slot_metrics(row, review, expected, case):
    timeline = row["timeline"]
    if not timeline:
        return {k: None for k in ("first_scene_ns", "first_evidence_ns", "visible_answer_ns", "final_answer_ns")}
    posted = timeline["posted_ns"]
    final = timeline["final_ns"]
    relay = timeline["relay"]
    hits = [r for r in relay if raw_sufficient(r, expected)
            and (final is None or r["app"]["delivered_ns"] <= final)]
    earlier = review.get("localization_relay_indices", [])
    used = []
    candidates = []
    if hits and (case["kind"] != "local" or earlier):
        for hit in hits:
            indices = {*earlier, hit["relay_index"]}
            needed = [r for r in relay if r["relay_index"] in indices]
            req(len(needed) == len(indices), "unknown localization proof index")
            if all(r["app"] and r["public_body"] for r in needed):
                latest = max(needed, key=lambda x: x["app"]["delivered_ns"])
                candidates.append((latest["app"]["delivered_ns"], needed))
    alternative = review.get("alternative_required_relay_indices", [])
    if alternative:
        req(review.get("alternative_proof"), "no evidenced alternative-proof explanation")
        used = [r for r in relay if r["relay_index"] in alternative]
        req(len(used) == len(set(alternative)) and all(r["app"] and r["public_body"] for r in used),
            "alternative proof does not bind all actual replies")
        candidates.append((max(r["app"]["delivered_ns"] for r in used), used))
    first_evidence, used = min(candidates, key=lambda row: row[0]) if candidates else (None, [])
    first = timeline["first_observed_scene_start"]
    fast = bool(first is not None and len(used) == 1 and first[2] == used[0]["relay_index"])
    grounded = (first_evidence is not None and final is not None and first_evidence <= final)
    text_ok = review["text_correct"] is True
    clarify = review.get("valid_clarification") is True
    checked_frame = review.get("visible_review_frame")
    req(checked_frame is None or review.get("visible_prefix_rationale"), "no rationale for reviewed stream")
    visible_ok = text_ok or review.get("interim_text_correct") is True
    view = (visible(timeline, expected, first_evidence, checked_frame)
            if visible_ok and first_evidence is not None and not clarify else None)
    if view and not review.get("visible_prefix_accepted", True):
        view = None
    if view and final is not None and view["at_ns"] > final:
        view = None
    return {
        "first_scene_ns": first[0] - posted if first else None,
        "first_evidence_ns": first_evidence - posted if first_evidence is not None else None,
        "visible_answer_ns": view["at_ns"] - posted if view else None,
        "final_answer_ns": final - posted if final is not None else None,
        "terminal_turn_ns": timeline["terminal_ns"] - posted,
        "first_call_sufficient": fast, "first_scene_tool": first[1] if first else None,
        "used_short_tool_anywhere": any(r["tool"] == SHORT for r in relay),
        "enough_call_types": [r["tool"] for r in used],
        "evidence_receipt_indices": [r["relay_index"] for r in used],
        "grounded_and_correct": bool(row["resources_reaped"] and row["geometry_unchanged"]
                                     and (text_ok and grounded or clarify)),
        "actual_reply_count": len(relay),
        "upstream_unbound_attempts": len(timeline["upstream_or_unbound_app_calls"]),
        "visible_reference": view, "call_states": call_state(timeline),
        "startup_ns": row["ready_ns"] - row["began_ns"] if row.get("ready_ns") else None,
        "closure_ns": row["ended_ns"] - final if final else None,
        "complete_slot_ns": row["ended_ns"] - row["began_ns"] if row.get("ended_ns") else None,
        "tool_wait_ns": timeline["tool_wait_ns"], "usage": timeline["usage"],
    }


def assess(verdict_path):
    blind_index = read(EVALUATOR / "TIMELINES_PRIVATE.json")
    verdict = read(verdict_path)
    by_id = {r["blind_id"]: r for r in verdict["slots"]}
    plan = final_plan()
    case_by_id = {c["case_id"]: c for c in plan["cases"]}
    truth_path = Path(verify(read(verify(plan["fixture_freeze"])["path"])["truth"])["path"])
    req(pin(truth_path)["sha256"] == plan["private_score_fingerprint"], "scoring bytes changed")
    truth = read(truth_path)
    by_case = {case: {} for case, _ in SEQUENCE}
    for row in blind_index["slots"]:
        case = row["case_id"]
        expected = dict(public_truth(truth, case), kind=case_by_id[case]["kind"])
        metrics = slot_metrics(row, by_id[row["blind_id"]], expected, case_by_id[case])
        by_case[case][row["arm"]] = {"slot": row["slot"], "blind_id": row["blind_id"],
                                   "review": by_id[row["blind_id"]], "timing": metrics, "result": row["result"]}
    pairs = []
    for key, order in SEQUENCE:
        rows = by_case[key]
        left, right = [rows.get(arm, {}).get("timing", {}) for arm in "AB"]
        same = all(r.get("grounded_and_correct") for r in (left, right))
        def compare(field):
            a, b = left.get(field), right.get(field)
            return 1 - b / a if a is not None and b is not None and a > 0 else None
        pairs.append({"case_id": key, "order": order, "same_quality": same,
                      "B_final_paired_gain": compare("final_answer_ns"),
                      "B_first_visible_paired_gain": compare("visible_answer_ns"),
                      "B_earlier_evidence": compare("first_evidence_ns"),
                      "arms": rows})
    families = {}
    for k in "XY":
        four = [p for p in pairs if p["case_id"].startswith(k)]
        final = [v["B_final_paired_gain"] for v in four if v["same_quality"] and v["B_final_paired_gain"] is not None]
        ev = [v["B_earlier_evidence"] for v in four if v["B_earlier_evidence"] is not None]
        families[k] = {"paired_quality_count": sum(v["same_quality"] for v in four),
                       "B_faster_final_count": sum(x > 0 for x in final),
                       "B_earlier_evidence_count": sum(x > 0 for x in ev),
                       "B_median_paired_final_gain": median(final) if len(final) == 4 else None}
    first_b = sum(p["arms"].get("B", {}).get("timing", {}).get("first_call_sufficient", False)
                  for p in pairs[:8])
    all_controls = all(p["same_quality"] for p in pairs[8:])
    gates = {
        "first_scene_call_sufficient": first_b >= 7,
        "earlier_evidence_at_least_three_in_each_family": all(v["B_earlier_evidence_count"] >= 3 for v in families.values()),
        "equal_grounded_main_quality": all(v["paired_quality_count"] == 4 for v in families.values()),
        "faster_and_median_at_least_ten_percent_in_each_family": all(
            v["B_faster_final_count"] >= 3 and v["B_median_paired_final_gain"] is not None
            and v["B_median_paired_final_gain"] >= .10 for v in families.values()),
        "both_controls_pass": all_controls,
    }
    return save(EVALUATOR / "VERDICT.json", {"blinded_verdict_input": pin(verdict_path),
                "raw_protocol_bound": pin(EVALUATOR / "TIMELINES_PRIVATE.json"),
                "B_first_sufficient_main": first_b, "families": families, "gates": gates,
                "eligible_for_plugin_integration_review": all(gates.values()), "pairs": pairs,
                "unrun": blind_index["unrun"]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("blind", "assess"))
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    print(freeze_blind() if args.action == "blind" else assess(args.review))

