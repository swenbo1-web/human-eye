"""Reconcile 054's real questions, scene calls, model input, public text and stop decisions."""
import argparse
import base64
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_center_nose_balance_051_review"))
from review051 import digest, read, same_native_bytes


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054")
INVENTORY_SHA = "46953eff949b899ad3cbe5e1ecacd3030c13582c8d0bde284067c43db3c01c8a"
PRODUCT = "31328f50b13f30ff464726351d26d045155843db"
TRUTH = Path(__file__).resolve().parents[1] / "m6_bilateral_change_evidence_053_review/RESULTS.json"
SLOTS = ("s01", "s02", "s03", "s04")


def inventory():
    path = ROOT / "RAW_INVENTORY.json"
    assert digest(path) == INVENTORY_SHA
    entries = read(path)["files"]
    assert len(entries) == len({e["relative"] for e in entries}) == 614
    size = 0
    for e in entries:
        path = (ROOT / e["relative"]).resolve()
        assert path.is_relative_to(ROOT.resolve()) and path.stat().st_size == e["bytes"]
        assert digest(path) == e["sha256"], path
        size += e["bytes"]
    assert size == 342700514
    return {"files": len(entries), "bytes": size, "sha256": INVENTORY_SHA}


def packets(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def app(leaf):
    folder = leaf / "app_protocol"
    frames = []
    with (folder / "RX.jsonl").open("rb") as stream:
        for stamp in packets(folder / "RX_TIMES.jsonl"):
            assert stamp["offset"] == stream.tell()
            line = stream.read(stamp["bytes"])
            assert line.endswith(b"\n") and (not frames or frames[-1][0] <= stamp["at_ns"])
            frames.append((stamp["at_ns"], json.loads(line)))
        assert not stream.read(1)
    return packets(folder / "TX.jsonl"), frames


def catalog_and_custody(leaf, frames):
    visible = read(leaf / "VISIBLE_CATALOG.json")["human_eye"]
    servers, = [e["result"]["data"] for _, e in frames if "data" in e.get("result", {})
                and any(s.get("name") == "human_eye" for s in e["result"]["data"])]
    tools = next(s["tools"] for s in servers if s["name"] == "human_eye")
    assert set(tools) == set(visible) and len(tools) == 7
    for key in visible:
        assert all(tools[key][k] == v for k, v in visible[key].items())
    refine = tools["human_eye_local_refine"]
    schema = refine["inputSchema"]["properties"]
    assert set(schema["op"]["enum"]) == {"review", "measure", "view_preview"}
    assert "opposite_eye_change" in schema["profile_detail"]["enum"] and "reference_ref" in schema
    cfg = read(leaf / "EFFECTIVE_READONLY.json")
    assert (cfg["model"], cfg["reasoning_effort"], cfg["sandbox"]) == ("gpt-5.6-sol", "medium", "read-only")
    result = read(leaf / "RESULT.json")
    assert result["product"]["commit"] == PRODUCT
    before, after = [read(leaf / f"READBACK_{stage}.json") for stage in ("BEFORE","AFTER")]
    assert before["probe"] == after["probe"] and before["scope"] == after["scope"]
    same_native_bytes(leaf / "NATIVE_BEFORE.npz", leaf / "NATIVE_AFTER.npz")
    assert not list((leaf / "delivery").glob("*.blend"))
    owner = read(leaf / "OWNER_EXIT.json")
    close = result["app_close"]
    assert owner["process_reaped"] and owner["exit_code"] == 0 and not owner["released_port"]["any_listener"]
    assert not close["forced"] and not close["pids"] and close["readers_joined"] and close["exit_code"] == 0
    assert all(v.get("pids_absent") for v in result["relay_shutdown"].values())


def preflight():
    leaf = ROOT / "preflight/app_001"
    tx, frames = app(leaf)
    catalog_and_custody(leaf, frames)
    assert not any(q["method"] == "turn/start" for q in tx)
    rpc = [q for q in tx if q["method"] == "mcpServer/tool/call"]
    responses = {e["id"]: e["result"] for _, e in frames if "result" in e}
    assert len(rpc) == 2
    bodies = [json.loads(responses[q["id"]]["content"][0]["text"])["bilateral_change"] for q in rpc]
    assert bodies[0]["status"] == "sampled" and bodies[1]["status"] == "unknown"
    return {"client_scene_calls": len(rpc), "second_refusal": bodies[1]["reason"]}


def png_key(data):
    binary = base64.b64decode(data, validate=True)
    assert binary.startswith(b"\x89PNG\r\n\x1a\n")
    return hashlib.sha256(binary).hexdigest(), len(binary)


def business(leaf, thread, turn):
    gates = read(leaf / "BUDGET.json")
    ledger = {row["sha256"]: row for row in gates["requests"]}
    calls = []
    for folder in (leaf / "service_wire").iterdir():
        outputs = {}
        for line in (folder / "OUT.jsonl").read_bytes().splitlines(keepends=True):
            reply = json.loads(line)
            if "id" in reply:
                outputs[reply["id"]] = (reply, len(line))
        for raw in (folder / "IN.jsonl").read_bytes().splitlines(keepends=True):
            q = json.loads(raw)
            if q.get("method") != "tools/call":
                continue
            g = ledger[hashlib.sha256(raw).hexdigest()]
            p = q["params"]
            m = p["_meta"]
            assert str(g["wrapper_pid"]) == folder.name and g["request_id"] == str(q["id"])
            assert p["name"] == g["tool"] and m["threadId"] == thread
            assert m["x-codex-turn-metadata"]["turn_id"] == turn
            assert m["callId"].startswith("exec-") and m["itemId"].startswith("ctc_")
            assert (p["name"] == "human_eye_scene_observe" or
                    p["name"] == "human_eye_local_refine" and p["arguments"]["op"] in {"review","measure","view_preview"})
            resp, size = outputs.get(q["id"], ({}, 0))
            content = resp.get("result", {}).get("content", [])
            body = json.loads(content[0]["text"]) if content else {}
            pictures = [png_key(z["data"]) for z in content if z["type"] == "image"]
            calls.append({"seq": g["sequence"], "id": m["callId"], "group": m["itemId"], "name": p["name"],
                          "args": p["arguments"], "ledger": g, "body": body, "bytes": size, "pngs": pictures})
    assert len(calls) == len(ledger) == gates["forwarded"] == gates["admitted"]
    return sorted(calls, key=lambda c: c["seq"]), gates["gate"]["cap"]


def checkpoint(slot, pair):
    key = {"s01":"balanced", "s02":"same", "s04":"light_over_subtle"}[slot]
    truth = read(TRUTH)["ordinary"][key]
    assert (pair["binding"]["before_stage"],pair["binding"]["current_stage"]) == (truth["before"],truth["current"])
    patch = pair["patch"]
    assert patch["status"] == "unknown" and patch["common"]["valid"] == 251 and patch["denominator"] == 377
    assert [patch["nominal"][k] for k in ("closer","farther","within_numeric_resolution")] == truth["nominal_counts"]
    for k, expected in truth["evidence"].items():
        rep = pair["representatives"][k]
        assert [rep["toward_temple_mm"], rep["up_mm"]] == expected["position_temple_up_mm"]
        assert abs(rep["nominal"]["change_toward_reference_mm"] - expected["nominal_toward_reference_mm"]) < 5e-5
        assert (rep["perturbations"]["status"],rep["perturbations"]["qualified"]) == (expected["status"],281)


def user_text(slot, group, public, final, posted):
    if not final:
        return None
    required = ("basis","center","review_site","alignment_limit","coverage")
    tag = "a86e5c859f" if slot == "s01" else "cedda09bf9_final_basis"
    marks = read(ROOT / f"audit/blind_001/sealed/{tag}.json")["independent_claims"]
    when = []
    for key in required:
        mark = marks[key]
        phrase = mark["whole_phrase_first_seen"]
        assert mark["final_quote"] in final
        at = next(at for at, item, words in public if item == mark["item"] and phrase in words)
        assert abs((at-posted)/1e6 - mark["first_seen_since_question_ms"]) < .00001
        when.append(at)
    assert group is not None and group <= max(when)
    return max(when)


def review_slot(slot, leaf, plan):
    tx, frames = app(leaf)
    catalog_and_custody(leaf, frames)
    question, = [q for q in tx if q["method"] == "turn/start"]
    prompt = question["params"]
    assert prompt == read(leaf / "turn_1/PROMPT.json")
    assert prompt["input"] == [{"type":"text","text":plan["prompt"],"text_elements":[]}]
    thread = prompt["threadId"]
    info = read(leaf / "turn_1/TURN.json")
    posted, turn = info["posted_ns"], info["turn_id"]
    calls, effective_cap = business(leaf, thread, turn)
    for role, file in (("comparison","comparative.blend"), ("selected","native/input.blend")):
        expected = plan["paired_files"][slot][role]
        assert digest(Path(expected["path"])) == digest(leaf / file) == expected["sha256"]
    app_execs, raw_groups, returns = {}, {}, {}
    partial, public = defaultdict(str), []
    end = final_at = last_usage = None
    final = ""
    for at, e in frames:
        p = e.get("params", {})
        event = e.get("method")
        if p.get("threadId") != thread:
            continue
        if event == "turn/completed" and p["turn"]["id"] == turn:
            end = (at, p["turn"]["status"])
        if p.get("turnId") != turn:
            continue
        it = p.get("item", {})
        kind = it.get("type")
        if kind == "mcpToolCall" and it["server"] == "human_eye" and event in {"item/started","item/completed"}:
            app_execs.setdefault(it["id"], it["tool"])
        if event == "rawResponseItem/completed" and kind == "custom_tool_call":
            raw_groups[it["id"]] = it["call_id"]
        if event == "rawResponseItem/completed" and kind == "custom_tool_call_output":
            returns[it["call_id"]] = (at, it["output"])
        if event == "thread/tokenUsage/updated":
            last_usage = p["tokenUsage"]["total"]
        if event == "item/agentMessage/delta":
            partial[p["itemId"]] += p["delta"]
            public.append((at,p["itemId"],partial[p["itemId"]]))
        if event == "item/completed" and kind == "agentMessage":
            assert partial[it["id"]] == it["text"]
            public.append((at,it["id"],it["text"]))
            if it.get("phase") == "final_answer":
                assert final_at is None
                final, final_at = it["text"], at
    assert end and last_usage
    ids = {c["id"]:c["name"] for c in calls}
    assert len(ids) == len(calls) and ids == app_execs
    obsolete = len(set(ids) | {c["group"] for c in calls})
    recorded = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    assert recorded["unique_combined_attempts"] == (len(ids) if slot == "s04" else obsolete)
    interrupted = any(q["method"] == "turn/interrupt" and q["params"]["turnId"] == turn for q in tx)
    assert interrupted == (end[1] == "interrupted") == (slot in {"s02","s03"})
    assert not interrupted or len(ids) < plan["tool_budget"] and end[0]-posted < plan["duration_ns"]
    pngs, held = Counter(), Counter()
    for c in calls:
        held.update((c["group"], *key) for key in c["pngs"])
    discovery_at = None
    for id_, client_call in raw_groups.items():
        at, output = returns.get(client_call,(None,None))
        if not isinstance(output,list):
            continue
        for z in output:
            if z["type"] == "input_image":
                pngs[(id_,*png_key(z["image_url"].split(",",1)[1]))] += 1
            if "Optionally use review with profile_detail=opposite_eye_change" in z.get("text",""):
                discovery_at = at if discovery_at is None else min(at,discovery_at)
    assert not (pngs-held)
    pair_calls = [c for c in calls if c["args"].get("profile_detail") == "opposite_eye_change"]
    pair_at = service_ms = None
    intake = "not_requested"
    if pair_calls:
        pair, = pair_calls
        checkpoint(slot,pair["body"]["bilateral_change"])
        row = pair["ledger"]
        service_ms = (row["wire_returned_ns"]-row["wire_sent_ns"])/1e6
        at, output = returns[raw_groups[pair["group"]]]
        if isinstance(output,list):
            assert any(is_same_json(part.get("text",""),pair["body"]) for part in output)
            pair_at, intake = at,"exact_ordinary_body_received"
        else:
            assert interrupted and output.startswith("aborted")
            intake = "service_returned_group_aborted"
    scope_notes = {}
    if slot == "s01":
        early = next(at for at, _, t in public if "上睑外半段和外眼角附近" in t)
        assert early < pair_at and "整片关系未被破坏" in final and "整片" in final
        scope_notes["early_upper_lid_suggestion_s"] = (early-posted)/1e9
    if slot == "s02":
        assert any("零位移、像素一致" in t for _,_,t in public)
    if slot == "s03":
        assert not pair_calls and any("049 QA temporary foreground reference" in t for _,_,t in public)
        limit_call, = [c for c in calls if c["body"].get("error") == "source_region_world_box_triangle_limit"]
        reduction, = recorded["relay_cap_changes"]
        assert reduction["effective_relay_cap"] == 11 and reduction["app_only"] == [limit_call["id"]]
        scope_notes["forwarded_error_mistaken_for_app_only_no"] = limit_call["seq"]
    assert bool(final) == (slot in {"s01","s04"})
    complete_at = user_text(slot,pair_at,public,final,posted)
    def seconds(stamp):
        return None if stamp is None else (stamp-posted)/1e9
    return {"attempts":len(calls), "count_using_group_ids":obsolete,
            "actual_guard_count":recorded["unique_combined_attempts"], "effective_relay_cap":effective_cap,
            "returned":sum(c["ledger"]["wire_returned_ns"] is not None for c in calls),
            "first_scene":calls[0]["args"].get("op",calls[0]["name"]), "first_scene_s":seconds(calls[0]["ledger"]["decided_ns"]),
            "option_in_observed_discovery_output_s":seconds(discovery_at),
            "pair_call_no":pair_calls[0]["seq"] if pair_calls else None, "pair_ordinary_call_ms":service_ms,
            "pair_receipt":intake, "pair_model_input_s":seconds(pair_at), "complete_grounded_s":seconds(complete_at),
            "final_s":seconds(final_at), "terminal_s":seconds(end[0]), "controller_interrupted":interrupted,
            "scene_reply_bytes":sum(c["bytes"] for c in calls), "model_images":pngs.total(),
            "model_png_bytes":sum(k[2]*v for k,v in pngs.items()), "token_usage":last_usage, **scope_notes}


def is_same_json(text, expected):
    try:
        return json.loads(text) == expected
    except ValueError:
        return False


def review():
    plan = read(ROOT / "intake/PLAN.json")
    assert plan["source"]["commit"] == PRODUCT and plan["tool_budget"] == 12 and plan["duration_ns"] == 300_000_000_000
    assert digest(TRUTH) == "ba4257ef543f51ba288fb855e3d388a80f83cf39b5a8bf5c6a6e1790a94e5d4c"
    assert plan["order"] == list(SLOTS)
    formal = ROOT / "formal"
    submitted_threads = [q["params"]["threadId"] for p in formal.rglob("TX.jsonl") if p.parent.name == "app_protocol"
                         for q in packets(p) if q["method"] == "turn/start"]
    assert len(submitted_threads) == len(set(submitted_threads)) == 4
    absent = read(formal / "formal_001/s04/RESULT.json")
    assert absent["status"] == "not_run" and not absent["calls"]
    assert not (formal / "formal_001/s04/turn_1/SUBMISSION_INTENT.json").exists()
    assert not (formal / "formal_001/s04/app_protocol/TX.jsonl").exists()
    evidence = {"inventory":inventory(), "preflight":preflight(), "slots":{}}
    for slot in SLOTS:
        leaf = formal / ("formal_remaining_001" if slot == "s04" else "formal_001") / slot
        evidence["slots"][slot] = review_slot(slot, leaf, plan)
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    dest = parser.parse_args().out
    result = json.dumps(review(), indent=2, ensure_ascii=False, allow_nan=False)
    if dest:
        dest.write_text(result+"\n", encoding="utf-8", newline="\n")
    else:
        print(result)
