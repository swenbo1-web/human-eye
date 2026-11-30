"""Recover the read-only treatment, visible answer clocks and resource counts from the original wires."""

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_eye_first_reply_019_review"))
from client_review import check_pictures, lines, load, native_calls, received, stdio_packets, wire_text
from replay_review import validate_summary

RT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020/runtime")
RUN = RT / "formal_001"
KEY = "decision_evidence"
ORIGINAL = ["status", "intent", "sections", "limits", "reading", KEY,
            "observation_snapshot", "image_delivery", "image_delivery_note"]
ANCHORS = ("first_decision", "full_layers", "complete")
# Read the decision in context. Leaving the skin alone is sufficient in a normal
# case; that same sentence does not identify an independently changed layer.
INCOMPLETE_FIRST = {"s01", "s07", "s08", "s09", "s10", "s18", "s28"}


def layout(body, first, arm):
    if body["status"] != "organized_observation":
        assert KEY not in body
        return False
    moved = first and arm == "B"
    original = ORIGINAL if "image_delivery" in body else ORIGINAL[:-2]
    keys = original[:2] + [KEY] + [k for k in original[2:] if k != KEY] if moved else original
    assert list(body) == keys
    validate_summary(body, body[KEY])
    return moved


def preflight():
    area = RT / "qualification_001"
    evidence = {}
    records = {}
    for info in load(area / "RESULT.json")["slots"]:
        name, arm = info["slot"], info["arm"]
        slot = area / name
        rows, refs, first = [], {}, True
        for file in sorted(slot.glob("CLIENT_ACTION_*.json")):
            r = load(file)
            parts = r["reply"]["content"]
            body = json.loads(parts[0]["text"])
            assert wire_text(body) == parts[0]["text"].encode()
            moved = layout(body, first, arm)
            if body["status"] == "organized_observation":
                first = False
            if "observation_snapshot" in body:
                refs[body["observation_snapshot"]["id"]] = "snapshot"
            for field in body.get("sections", [body]):
                if "evidence_ref" in field:
                    refs[field["evidence_ref"]] = "ref-" + field["evidence"]
            text = wire_text({k: body[k] for k in ORIGINAL if k in body} if KEY in body else body).decode()
            for opaque, normalized in refs.items():
                text = text.replace(opaque, normalized)
            assert "eye-state-" not in text and '"eye-' not in text
            rows.append((text, parts[1:], r["reply"]["isError"]))
            evidence.setdefault(name, []).append({"status": body["status"], "moved": moved, "images": len(parts)-1})
        measured = [(load(p)["new_capture"], load(p)["native_render_count"]) for p in sorted(slot.rglob("MEASURED_PROCESSING.json"))]
        records[name] = rows, measured
    assert records["q01"] == records["q02"] and records["q04"] == records["q05"]
    assert records["q03"][0][0] == records["q02"][0][2]
    assert sum(row["moved"] for entries in evidence.values() for row in entries) == 3
    return evidence


def texts(slot, blind, marks, turn, frames):
    anchors = load(RT / "adjudication_items" / marks)
    readers = [load(RT / "blind_review_marks" / reader / marks) for reader in ("reader_01", "reader_02")]
    events, clocks, running = blind["events"], {}, defaultdict(str)
    reached = Counter()
    n = 0
    for ns, row in frames:
        params = row.get("params", {})
        if params.get("turnId") != turn["turn_id"]:
            continue
        item = params.get("item", {})
        delta = row.get("method") == "item/agentMessage/delta"
        if not (delta or (row.get("method") == "item/completed" and item.get("type") == "agentMessage")):
            continue
        mid = params["itemId"] if delta else item["id"]
        chunk = params["delta"] if delta else item["text"]
        running[mid] = running[mid] + chunk if delta else chunk
        shown = events[n]
        n += 1
        when = (ns - turn["posted_ns"]) / 1e9
        assert (n, mid, chunk, "delta" if delta else "completed") == (shown["row"], shown["message"], shown["text"], shown["kind"])
        assert abs(shown["elapsed_ms"] - 1000*when) < .00001
        for reader, packet in enumerate([anchors, *readers]):
            for marker in ANCHORS:
                a = packet[marker]
                if a["row"] == n:
                    assert a["quote"] in running[mid]
                    if "elapsed_ms" in a:
                        assert abs(a["elapsed_ms"] - 1000*when) < .00001
                    reached[reader] += 1
                    if reader == 0:
                        clocks[marker] = when
        if not delta and item.get("phase") == "final_answer":
            assert item["text"] == blind["final"] == (slot / "turn_1/FINAL.txt").read_text(encoding="utf8").rstrip("\r\n")
            assert ns == turn["final_ns"]
            clocks["final"] = when
    assert n == len(events) and reached == {0: 3, 1: 3, 2: 3}
    assert clocks["first_decision"] <= clocks["full_layers"] <= clocks["complete"] <= clocks["final"]
    first_complete = slot.name not in INCOMPLETE_FIRST
    assert anchors["first_full_grounded"] == first_complete and anchors["final_grounded"]
    assert not any(anchors[k] for k in ("wrong_operation", "single_factor_overclaim", "normal_false_adjust", "hidden_false_certainty"))
    return {"clocks_s": clocks, "first_all_layers": first_complete, "sentence": anchors["layer_timing_relation"],
            "first_quote": anchors["first_decision"]["quote"], "full_layers_quote": anchors["full_layers"]["quote"]}


def scene(slot, spec, turn, frames, counts):
    packets, native = stdio_packets(slot), native_calls(slot)
    origins, seen, pending, host_done = {}, defaultdict(set), {}, []
    start = turn["posted_ns"]
    first_integrated = first_call = None
    for ns, row in frames:
        p = row.get("params", {})
        if p.get("turnId") != turn["turn_id"]:
            continue
        item, method = p.get("item", {}), row.get("method")
        if item.get("type") != "mcpToolCall":
            continue
        server, call = item["server"], item["id"]
        if server == "codex":
            assert item["arguments"] == {} and item["tool"] in {"list_mcp_resources", "list_mcp_resource_templates"}
            assert call not in packets and call not in native
            if method == "item/started":
                assert call not in pending
                pending[call] = (p["threadId"], p["turnId"], item["tool"])
            elif method == "item/completed":
                assert pending.pop(call) == (p["threadId"], p["turnId"], item["tool"])
                fragment, = item["result"]["content"]
                key = "resources" if item["tool"] == "list_mcp_resources" else "resourceTemplates"
                assert json.loads(fragment["text"]) == {key: []}
                host_done.append(call)
            continue
        if method == "item/started" and first_call is None:
            first_call = (ns - start)/1e9
        if method != "item/completed":
            continue
        args, out, meta = packets.pop(call)
        assert (meta["thread_id"], meta["turn_id"], meta["model"], meta["reasoning_effort"]) == (
            p["threadId"], p["turnId"], "gpt-5.6-sol", "medium")
        parts = out["content"]
        assert item["arguments"] == args and item["result"]["content"] == parts and not out.get("isError")
        counts["business_calls"] += 1
        text = parts[0]["text"]
        body = json.loads(text)
        if server == "human_eye":
            assert item["tool"] == "human_eye_connection_status" and not args
            assert body["runtime_identity"]["build_id"].startswith("sha256:3227b50f")
            counts["status_calls"] += 1
            continue
        assert server == "eye_observation" and item["tool"] == "observe_eye_region"
        folder, original_args = native.pop(call)
        assert args == original_args and wire_text(body) == text.encode()
        assert text.encode() == wire_text(load(folder/"PUBLIC_RESULT.json"))
        counts["eye_replies"] += 1
        counts["eye_text_bytes"] += len(text.encode())
        check_pictures("B", body, args, folder, parts, origins, seen, counts)
        moved = layout(body, first_integrated is None, spec["arm"])
        counts["moved"] += int(moved)
        if first_integrated is None and body["status"] == "organized_observation":
            first_integrated = (ns - start)/1e9
            offset = text.encode().index(b'"decision_evidence"')
    assert not (packets or native or pending) and first_integrated is not None
    assert len(host_done) == load(slot / "turn_1/HOST_METADATA.json")["completed_items"]
    counts["host_empty_events"] += len(host_done)
    return first_call, first_integrated, offset


def costs(slot, result, frames, counts):
    budget = load(slot / "BUDGET.json")
    assert budget["budget_rejects"] == 0 and budget["admitted"] == budget["forwarded"] == budget["returned"] <= 30
    usage = [r["params"]["tokenUsage"]["total"] for _,r in frames if r.get("method") == "thread/tokenUsage/updated"][-1]
    counts.update({k: usage[k] for k in ("inputTokens", "cachedInputTokens", "outputTokens")})
    counts["uncached_input"] += usage["inputTokens"] - usage["cachedInputTokens"]
    counts["slot_wall_ns"] += result["ended_ns"]-result["began_ns"]
    for path in slot.rglob("MEASURED_PROCESSING.json"):
        work = load(path)
        counts["new_captures"] += int(work["new_capture"])
        counts["renders"] += work["native_render_count"]
    assert result["app_close"]["readers_joined"] and not result["app_close"]["pids"]
    assert result["app_close"]["exit_code"] == result["gui_close"]["exit_code"] == 0
    assert result["gui_close"]["process_reaped"] and not result["gui_close"]["released_port"]["any_listener"]


def stats(pairs):
    names = ("first_call", "first_integrated", *ANCHORS, "final", "after_first_integrated")
    output = {}
    for label, selected in (("all", pairs), ("richie", [p for p in pairs if p["character"] == "richie"]),
                            ("yunhex", [p for p in pairs if p["character"] == "yunhex"]),
                            ("other_13_excluding_s27_claim", [p for p in pairs if p["pair"] != 14])):
        rows = {}
        for name in names:
            gains = [p["A_minus_B_seconds"][name] for p in selected]
            rows[name] = {"pairs": len(gains), "B_earlier": sum(v > 0 for v in gains), "median_A_minus_B_s": median(gains)}
        output[label] = rows
    return output


def main():
    frozen_path = HERE / "FROZEN_PAIRS.json"
    assert hashlib.sha256(frozen_path.read_bytes()).hexdigest() == "35dc25d4f0b5a8f721337ad63cea6658ae37f5b182d1b112d45a0b9020899cff"
    groups = load(frozen_path)["pairs"]
    specs = {r["id"]: r for r in load(RT / "FORMAL_PLAN.json")["slots"]}
    mapping = {load(p)["slot"]: p.name for p in (RT / "blind_mapping").glob("r*.json")}
    assert set(mapping) == set(specs) == {f"s{i:02d}" for i in range(1, 29)}
    catalog, threads, turns, pairs = None, set(), set(), []
    totals = {arm: Counter() for arm in "AB"}
    for g in groups:
        pair = {k:g[k] for k in ("pair", "character", "condition_private", "run_order")}
        for i, arm in enumerate(g["run_order"]):
            name = f"s{2*g['pair']-1+i:02d}"
            slot, spec = RUN / name, specs[name]
            assert (spec["pair"], spec["arm"], spec["case"]) == (g["pair"], arm, g["case"])
            result, turn = load(slot/"RESULT.json"), load(slot/"turn_1/TURN.json")
            assert result["status"] == turn["status"] == "pass" and result["observed_turn_submissions"] == 1
            assert turn["terminal"]["status"] == "completed" and turn["final_ns"] <= turn["budget_deadline_ns"]
            req, = (r["params"] for r in lines(slot/"app_protocol/TX.jsonl") if r.get("method") == "turn/start")
            prompt = req["input"][0]["text"]
            assert hashlib.sha256(prompt.encode()).hexdigest() == g["prompt_utf8_sha256"]
            assert req["threadId"] == result["opened"]["thread_id"] and req["threadId"] not in threads
            threads.add(req["threadId"])
            assert turn["turn_id"] not in turns
            turns.add(turn["turn_id"])
            current_catalog = {entry["name"]: entry["tools"] for entry in load(slot/"APP_CATALOG.json")["data"] if entry["tools"]}
            if catalog is None:
                catalog = current_catalog
            assert current_catalog == catalog
            frames = list(received(slot))
            end, = (r["params"]["turn"] for _,r in frames if r.get("method") == "turn/completed")
            assert end["id"] == turn["turn_id"] and end["status"] == "completed"
            blind = load(RT / "blind_review" / mapping[name])
            assert blind["question"] == prompt and not blind["ended_without_final"]
            first_call, first_integrated, offset = scene(slot, spec, turn, frames, totals[arm])
            reviewed = texts(slot, blind, mapping[name], turn, frames)
            c = reviewed["clocks_s"]
            assert first_integrated <= c["first_decision"]
            c.update(first_call=first_call, first_integrated=first_integrated, after_first_integrated=c["complete"]-first_integrated)
            pair[arm] = {"slot": name, "first_summary_byte_offset": offset, **reviewed}
            costs(slot, result, frames, totals[arm])
        ca, cb = (pair[a]["clocks_s"] for a in "AB")
        pair["A_minus_B_seconds"] = {k: ca[k]-cb[k] for k in ca}
        pairs.append(pair)
    assert len(threads) == len(turns) == 28
    output = {"qualification": preflight(), "formal": {"independent_threads":len(threads), "completed":len(turns),
              "batch_wall_s":load(RUN/"RESULT.json")["wall_ns"]/1e9, "totals":totals, "paired_summary":stats(pairs),
              "pairs":pairs, "catalog":{s:list(tools) for s,tools in catalog.items()}}}
    (HERE/"CLIENT.json").write_bytes((json.dumps(output, ensure_ascii=False, indent=2)+"\n").encode())
    print(totals, output["formal"]["paired_summary"]["all"])


if __name__ == "__main__":
    main()
