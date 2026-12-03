"""Audit the two new Fengchi sessions from their original service and client records."""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_readonly_model_review_054_review"))
import review054 as prior

ROOT = prior.ROOT.with_name(prior.ROOT.name + "-R1")
INDEX = "1892fcd1cfbbd18ad207298ca76b809fafcdac1d54ea132652d243ea0744ef89"
SLOTS = {"s02": "4d3772797a", "s03": "9277625bbf"}
UNKNOWN = "historical_live_reopen_does_not_match_pinned_draft"
read = prior.read


def inventory():
    path = ROOT / "RAW_INVENTORY.json"
    assert prior.digest(path) == INDEX
    entries = read(path)["files"]
    assert len(entries) == len({v["relative"] for v in entries}) == 483
    for row in entries:
        child = (ROOT / row["relative"]).resolve()
        assert child.is_relative_to(ROOT.resolve()) and child.stat().st_size == row["bytes"]
        assert prior.digest(child) == row["sha256"]
    size = sum(v["bytes"] for v in entries)
    assert size == 206764426
    return {"files": len(entries), "bytes": size, "sha256": INDEX}


def registered(slot, body):
    pair = body["bilateral_change"]
    assert body["read_only"] and body["writes"] == pair["writes"] == 0
    if slot == "s02":
        prior.checkpoint(slot, pair)
        assert pair["binding"]["before_file_sha256"] == pair["binding"]["current_file_sha256"]
        assert pair["patch"]["nominal"]["within_numeric_resolution"] == 251
    else:
        assert pair == {"status": "unknown", "reason": UNKNOWN, "writes": 0}
    return pair["status"]


def preflight(slot):
    leaf = ROOT / "preflight/app_002" / slot
    tx, frames = prior.app(leaf)
    prior.catalog_and_custody(leaf, frames)
    assert not any(q["method"] == "turn/start" for q in tx)
    q, = [q for q in tx if q["method"] == "mcpServer/tool/call"]
    reply, = [e["result"] for _, e in frames if e.get("id") == q["id"]]
    assert q["params"]["arguments"]["profile_detail"] == "opposite_eye_change"
    return registered(slot, json.loads(reply["content"][0]["text"]))


def boundary():
    result = {}
    for name, expected in (("one_group", (13, 12)), ("arrival_and_app_only", (13, 11)),
                           ("original_deadline", (0, 0))):
        leaf = ROOT / "counter/boundary_001" / name
        record = read(leaf / "RESULT.json")
        assert record["registered_cap"] == 12
        assert (record["unique_combined_attempts"], record["returned"]) == expected
        assert record["forwarded"] == record["returned"]
        rx = {v["id"]: v["result"] for v in prior.packets(leaf / "CLIENT_RX.jsonl")}
        downstream = {i for i, v in rx.items() if '"inert":true' in v["content"][0]["text"]}
        if name == "original_deadline":
            assert not downstream
            assert rx[1]["isError"] and "deadline has passed" in rx[1]["content"][0]["text"]
        else:
            assert json.loads(rx[12]["content"][0]["text"])["received"] == 12
            assert "No downstream tool was called" in rx[13]["content"][0]["text"] and rx[13]["isError"]
            assert downstream == set(range(1 if name == "one_group" else 2, 13))
        if name == "arrival_and_app_only":
            assert len(record["actual_app_only_attempts"]) == 1 and rx[6]["isError"]
        result[name] = {"attempts": expected[0], "downstream_replies": len(downstream)}
    return result


def history(root, slot):
    turnfile, = (root / "formal").glob("*/" + slot + "/turn_1/TURN.json")
    leaf = turnfile.parents[1]
    posted = read(turnfile)
    prompt = read(leaf / "turn_1/PROMPT.json")
    calls, cap = prior.business(leaf, prompt["threadId"], posted["turn_id"])
    return leaf, posted, prompt, calls, cap


def navigation(root, slot):
    _, _, _, calls, _ = history(root, slot)
    compare = [c["seq"] for c in calls if c["args"].get("profile_detail") == "opposite_eye_change"]
    views = [c for c in calls if c["args"].get("op") == "view_preview"]
    out = {"attempts": len(calls), "first": calls[0]["args"].get("op", calls[0]["name"]),
           "first_view_seq": views[0]["seq"] if views else None, "pair_call": compare}
    if not views or not views[0]["pngs"]:
        return out
    hints = views[0]["body"]["next_requests"]
    assert set(hints) == {"review", "measure", "view_impact"}
    measure, = [c for c in calls if c["args"].get("op") == "measure"]
    assert all(measure["args"].get(k) == v for k, v in hints["measure"].items())
    assert measure["body"]["reason"] == "local_refine_approved_anchor_no_longer_on_source_face"
    impact, = [c for c in calls if c["args"] == hints["view_impact"]]
    return {**out, "offered": list(hints), "measure_seq": measure["seq"],
            "extra_measure_args": sorted(measure["args"].keys() - hints["measure"].keys()),
            "same_impact_args_seq": impact["seq"]}


def session(slot):
    leaf, posted, prompt, calls, cap = history(ROOT, slot)
    _, _, old_prompt, _, _ = history(prior.ROOT, slot)
    assert prompt["input"] == old_prompt["input"] and prompt["threadId"] != old_prompt["threadId"]
    plan = read(prior.ROOT / "intake/PLAN.json")
    for role, name in (("comparison", "comparative.blend"), ("selected", "native/input.blend")):
        assert prior.digest(leaf / name) == plan["paired_files"][slot][role]["sha256"]
    tx, frames = prior.app(leaf)
    prior.catalog_and_custody(leaf, frames)
    tool = read(leaf / "VISIBLE_CATALOG.json")["human_eye"]["human_eye_local_refine"]
    assert "Start with view_preview" in tool["description"]
    ref_help = tool["inputSchema"]["properties"]["reference_ref"]["description"]
    assert "only with review and profile_detail=opposite_eye." in ref_help
    assert "with profile_detail=opposite_eye_change." in ref_help
    assert [q["params"] for q in tx if q["method"] == "turn/start"] == [prompt]
    assert not any(q["method"] == "turn/interrupt" for q in tx)
    groups, outputs, starts, finishes = {}, {}, {}, {}
    partial, visible = defaultdict(str), []
    last_usage = final = final_at = terminal = None
    for at, frame in frames:
        p, event = frame.get("params", {}), frame.get("method")
        if p.get("threadId") != prompt["threadId"]:
            continue
        if event == "turn/completed" and p["turn"]["id"] == posted["turn_id"]:
            terminal = p["turn"]["status"]
        if p.get("turnId") != posted["turn_id"]:
            continue
        item = p.get("item", {})
        if item.get("type") == "mcpToolCall" and item["server"] == "human_eye":
            if event == "item/started":
                starts[item["id"]] = item["tool"]
            if event == "item/completed":
                finishes[item["id"]] = item["tool"]
        if event == "rawResponseItem/completed" and item.get("type") == "custom_tool_call":
            groups[item["id"]] = item["call_id"]
        if event == "rawResponseItem/completed" and item.get("type") == "custom_tool_call_output":
            outputs[item["call_id"]] = (at, item["output"])
        if event == "thread/tokenUsage/updated":
            last_usage = p["tokenUsage"]["total"]
        if event == "item/agentMessage/delta":
            partial[p["itemId"]] += p["delta"]
            visible.append((at, p["itemId"], partial[p["itemId"]]))
        if event == "item/completed" and item.get("phase") == "final_answer":
            assert partial[item["id"]] == item["text"]
            final, final_at = item["text"], at
    assert terminal == "completed" and final and last_usage
    assert starts == finishes == {c["id"]: c["name"] for c in calls}
    assert cap == 12 and len(starts) == len(calls) == (7 if slot == "s02" else 5)
    assert all(c["ledger"]["wire_returned_ns"] for c in calls)
    assert calls[0]["args"]["op"] == "view_preview"
    from_service, in_model = Counter(), Counter()
    for c in calls:
        from_service.update((c["group"], *png) for png in c["pngs"])
    for group, call_id in groups.items():
        _, output = outputs[call_id]
        if isinstance(output, list):
            in_model.update((group, *prior.png_key(p["image_url"].split(",", 1)[1]))
                            for p in output if p["type"] == "input_image")
    assert not (in_model - from_service) and in_model.total() == (6 if slot == "s02" else 0)

    def receipt(c):
        at, output = outputs[groups[c["group"]]]
        assert any(prior.is_same_json(p.get("text", ""), c["body"]) for p in output)
        return at

    paired, = [c for c in calls if "bilateral_change" in c["body"]]
    pair_at = receipt(paired)
    status = registered(slot, paired["body"])
    current, = [c for c in calls if "opposite_eye_comparison" in c["body"]]
    receipt(current)
    geom = current["body"]["opposite_eye_comparison"]
    if slot == "s02":
        assert "0.307 mm" in final and geom["patch"]["valid"] == 251
        assert "无效/冗余存稿" in final
    else:
        assert geom["section"]["reference"]["reason"] == "foreign_first_layer"
        assert geom["patch"]["valid"] == 248 and geom["patch"]["total"] == 377
        assert abs(geom["section"]["target"]["center_sag_mm"] - 0.05725725) < 1e-8
        assert calls[0]["body"]["error"].endswith("local_refine_visual_independent_renderer_failed")
        receipt(calls[0])
        worker, = (leaf / "delivery").rglob("RENDER_PROCESS.json")
        assert read(worker)["exit_code"] == 21 and read(worker)["reaped"]
        assert "local_refine_visual_independent_state_not_verified" in worker.with_name("RENDER.log").read_text("utf-8")
    scores = read(ROOT / "audit/blind_001/sealed" / (SLOTS[slot] + ".json"))["independent_claims"]
    required = ("same_draft", "coverage") if slot == "s02" else ("known_unavailable", "coverage")
    found = []
    for role in required:
        mark = scores[role]
        at = next(at for at, item_id, t in visible if item_id == mark["item"] and mark["quote"] in t)
        assert abs((at - posted["posted_ns"])/1e6 - mark["first_seen_since_question_ms"]) < 1e-5
        assert mark["quote"] in final
        found.append(at)
    assert pair_at < max(found) <= final_at
    return {"model_thread": prompt["threadId"], "actual_calls": len(starts), "first_sufficient": False,
            "paired_result": status, "paired_call": paired["seq"], "current_comparable": geom["patch"]["valid"],
            "model_png": in_model.total(), "model_png_bytes": sum(k[2]*n for k,n in in_model.items()),
            "time_since_question_s": {k: (v - posted["posted_ns"])/1e9 for k,v in
                                      (("pair_received", pair_at), ("first_complete", max(found)), ("final", final_at))},
            "wall_s": read(leaf / "RESULT.json")["wall_ns"]/1e9, "usage": last_usage}


def review():
    outputs = {"inventory": inventory(), "preflight": {s: preflight(s) for s in SLOTS},
               "counter": boundary(), "sessions": {s: session(s) for s in SLOTS}}
    routes = {k: {s: navigation(r, s) for s in slots} for k,r,slots in
              (("054", prior.ROOT, prior.SLOTS), ("054-R1", ROOT, SLOTS))}
    assert [x["attempts"] for x in routes["054"].values()] == [8, 9, 7, 7]
    assert len({q["params"]["threadId"] for p in (ROOT/"formal").glob("*/*/app_protocol/TX.jsonl")
                for q in prior.packets(p) if q["method"] == "turn/start"}) == 2
    output_tokens = sum(s["usage"]["outputTokens"] for s in outputs["sessions"].values())
    assert output_tokens == 4365
    for field, expected in (("inputTokens", 168168), ("cachedInputTokens", 113664), ("reasoningOutputTokens", 2039)):
        assert sum(s["usage"][field] for s in outputs["sessions"].values()) == expected
    return {**outputs, "routes_on_same_product": routes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    dest = parser.parse_args().out
    content = json.dumps(review(), indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if dest:
        dest.write_text(content, encoding="utf-8", newline="\n")
    else:
        print(content)
