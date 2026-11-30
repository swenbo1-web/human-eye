"""Bind each paid turn to its actual reply, source pixels and visible text clock."""

import base64
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "m6_plugin_eye_cause_018_review")]
from baseline import image_origins, native_calls
from interaction import lines, load, received, stdio_packets

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019")
RT = ROOT / "runtime"
RUN = RT / "formal_001"
MIXED = {
    "s01": "且存在独立的着色法线差异", "s02": "至少要把“形体层”和“法线/平滑层”分开检查",
    "s03": "角点/自定义法线（着色法线）层", "s04": "同时还应检查主皮肤的角点/分裂着色法线层",
}


def wire_text(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def placement(text, body):
    # An offline reserialization under the same encoder. No new payload was sent.
    raw = text.encode()
    assert wire_text(body) == raw
    key = b'"decision_evidence"'
    reorder = {f: body[f] for f in ("status", "intent", "decision_evidence")}
    trial = wire_text({**reorder, **body})
    assert json.loads(trial) == body and len(trial) == len(raw)
    return {"actual_prefix_bytes": raw.index(key), "offline_prefix_bytes": trial.index(key),
            "total_text_bytes": len(raw)}


def check_pictures(arm, body, args, folder, content, origins, seen, counts):
    images = [base64.b64decode(p["data"], validate=True) for p in content[1:]]
    counts["pngs"] += len(images)
    counts["png_bytes"] += sum(map(len, images))
    if body["status"] == "observation_unavailable":
        assert not images and body["reason"] == "specify_one_evidence_section_purpose_or_reference"
        counts["argument_errors"] += 1
        return set()

    archived = body["status"] == "snapshot_detail"
    expected = []
    for section in body.get("sections", [body]):
        ref = section["evidence_ref"]
        if archived:
            assert ref == args["evidence_ref"] and ref in origins
        else:
            origins[ref] = folder
        if args.get("include_images", not archived):
            source = image_origins(section, origins[ref])
            for frame, (role, digest, size) in zip(section["facts"].get("frames", []), source, strict=True):
                expected.append((ref, role, frame["crop_xyxy"], digest, size))
    attached_roles = set()
    if arm == "A":
        assert len(images) == len(expected)
        for img, (_, role, _, digest, size) in zip(images, expected):
            assert hashlib.sha256(img).hexdigest() == digest and len(img) == size
            attached_roles.add(role)
        return attached_roles

    mapping = body.get("image_delivery", [])
    assert len(mapping) == len(expected)
    lookup = seen[body["observation_snapshot"]["id"]]
    attached = set()
    for row, (ref, role, crop, digest, size) in zip(mapping, expected):
        assert (row["evidence_ref"], row["surface"]+"_"+row["lighting"], row["crop_xyxy"],
                row["png_sha256"], row["png_bytes"]) == (ref, role, crop, digest, size)
        kind, index = row["delivery"], row["attachment_index"]
        counts[kind] += 1
        counts["requested_png_bytes"] += size
        if archived and args.get("include_images"):
            assert kind == "attached"
        if kind == "earlier_reply":
            assert digest in lookup and index is None
            continue
        if kind == "attached":
            assert index not in attached
            attached.add(index)
        else:
            assert kind == "same_reply" and index in attached
        data = images[index]
        assert len(data) == size and hashlib.sha256(data).hexdigest() == digest
        attached_roles.add(role)
    assert attached == set(range(len(images)))
    lookup.update(hashlib.sha256(im).hexdigest() for im in images)
    return attached_roles


def review_turn(slot, spec, n, bid, mark, frames, packets, native, origins, seen, counts):
    turn = load(slot / f"turn_{n}/TURN.json")
    blind = load(RT / "blind_review" / (bid + ".json"))
    question = spec["prompt"] if n == 1 else spec["followup"]
    assert blind["question"] == question
    text_by_item = defaultdict(str)
    clocks, arrivals, hosts = {}, set(), []
    host_results = {}
    terminal = None
    visible_n = 0
    complete_final = None
    first_layout = None
    received_light_roles = set()
    readers = {r: load(RT / "blind_review_marks" / r / (bid + ".json")) for r in ("reader_01", "reader_02")}
    reader_times = {}
    for ns, row in frames:
        p = row.get("params", {})
        if row.get("method") == "turn/completed" and p["turn"]["id"] == turn["turn_id"]:
            assert terminal is None
            terminal = p["turn"]["status"]
        if p.get("turnId") != turn["turn_id"]:
            continue
        method = row.get("method")
        item = p.get("item", {})
        t = (ns - turn["posted_ns"]) / 1e9
        if method == "item/started" and item.get("server") == "codex":
            assert item["tool"] in {"list_mcp_resources", "list_mcp_resource_templates"} and item["arguments"] == {}
            hosts.append(item["tool"])
        if method == "item/completed" and item.get("server") == "codex":
            block, = item["result"]["content"]
            result = json.loads(block["text"])
            key = "resources" if item["tool"] == "list_mcp_resources" else "resourceTemplates"
            assert result == {key: []}
            host_results[item["tool"]] = result
        if method == "item/completed" and item.get("server") == "human_eye":
            args, out, meta = packets.pop(item["id"])
            assert item["tool"] == "human_eye_connection_status" and args == item["arguments"] == {}
            assert meta["turn_id"] == turn["turn_id"] and out["content"] == item["result"]["content"]
            payload, = out["content"]
            assert json.loads(payload["text"])["runtime_identity"]["build_id"].startswith("sha256:3227b50f")
            counts["status_replies"] += 1
            counts["scene_replies"] += 1
            counts["text_bytes"] += len(payload["text"].encode())
            continue
        if method == "item/completed" and item.get("server") == "eye_observation":
            args, out, meta = packets.pop(item["id"])
            folder, original_args = native.pop(item["id"])
            assert args == original_args == item["arguments"] and out["content"] == item["result"]["content"]
            assert meta["thread_id"] == p["threadId"] and meta["turn_id"] == p["turnId"]
            assert meta["model"] == "gpt-5.6-sol" and meta["reasoning_effort"] == "medium"
            counts["scene_replies"] += 1
            content = out["content"]
            text = content[0]["text"]
            body = json.loads(text)
            counts["text_bytes"] += len(text.encode())
            assert body == load(folder / "PUBLIC_RESULT.json")
            assert (body["status"] == "observation_unavailable") == bool(out.get("isError"))
            roles = check_pictures(spec["arm"], body, args, folder, content, origins, seen, counts)
            received_light_roles.update(roles)
            if {"current_current", "current_reference"} <= received_light_roles:
                clocks.setdefault("both_light_crops_this_turn_s", t)
            if body["status"] != "observation_unavailable":
                arrivals.update(s["evidence"] for s in body.get("sections", [body]))
            if {"surface", "normals", "lighting", "appearance"} <= arrivals:
                clocks.setdefault("four_categories_this_turn_s", t)
            if "decision_evidence" in body and first_layout is None:
                first_layout = placement(text, body)
            continue
        delta = method == "item/agentMessage/delta"
        if not (delta or (method == "item/completed" and item.get("type") == "agentMessage")):
            continue
        msg = p["itemId"] if delta else item["id"]
        text = p["delta"] if delta else item["text"]
        text_by_item[msg] = text_by_item[msg] + text if delta else text
        evt = blind["events"][visible_n]
        visible_n += 1
        assert (visible_n, msg, text, "delta" if delta else "completed") == (
            evt["row"], evt["message"], evt["text"], evt["kind"])
        assert abs(evt["elapsed_ms"]-1000*t) < .00001
        for name in ("first", "complete"):
            anchor = mark[name]
            if anchor["row"] == visible_n:
                assert anchor["quote"] in text_by_item[msg] and arrivals
                clocks[name+"_s"] = t
        if slot.name in MIXED and MIXED[slot.name] in text_by_item[msg]:
            clocks.setdefault("both_layers_explicit_s", t)
        for r, reading in readers.items():
            m = reading.get("sufficient")
            if m and visible_n == m["row"]:
                assert m["quote"] in text_by_item[msg] and abs(t*1000-m["elapsed_ms"]) < .001
                reader_times[r] = t
        if not delta and item.get("phase") == "final_answer":
            assert text == blind["final"] == (slot / f"turn_{n}" / "FINAL.txt").read_text(encoding="utf8").rstrip("\r\n")
            complete_final = t
    assert visible_n == len(blind["events"]) and clocks["first_s"] <= clocks["complete_s"]
    assert (complete_final is not None) == mark["final_grounded_correct"]
    assert terminal == ("completed" if complete_final is not None else "interrupted")
    assert set(hosts) == set(host_results) and len(reader_times) == 2
    if hosts:
        assert set(hosts) == {"list_mcp_resources", "list_mcp_resource_templates"} and complete_final is None
    return {"slot": slot.name, "turn": n, "family": spec["family"], "arm": spec["arm"], "case": spec["case"],
            **clocks, "first_correct": mark["first_grounded_correct"], "first_all_layers": mark["first_layer_complete"],
            "first_quote": mark["first"]["quote"], "complete_quote": mark["complete"]["quote"],
            "final_s": complete_final, "host_directory_requests": hosts, "summary": first_layout,
            "blind_reader_sufficient_s": reader_times}


def lifecycle():
    source = RT / "qualification_001"
    def actions(name):
        results = []
        for p in sorted((source / name).glob("CLIENT_ACTION_*.json")):
            out = load(p)["reply"]["content"]
            b = json.loads(out[0]["text"])
            results.append((b.get("observation_snapshot", {}).get("id"),
                            [hashlib.sha256(base64.b64decode(t["data"])).hexdigest() for t in out[1:]]))
        return results
    old, b, new = actions("q01"), actions("q02"), actions("q03")
    assert [len(row[1]) for row in b] == [1, 0, 2, 1, 2, 0]
    assert b[0][0] == b[1][0] == b[2][0] == b[4][0] and b[3][0] == b[5][0] != b[0][0]
    assert b[2] == b[4] and new[0][1] and new[0][0] not in {b[0][0], b[3][0]}
    edit = json.loads(load(source / "q02/QASTATE_EDIT.json")["response"]["result"]["result"])
    assert edit["before"] != edit["after"]
    reads = {}
    for name in ("q01", "q02"):
        rows = [load(p) for p in sorted((source/name).rglob("MEASURED_PROCESSING.json"))]
        reads[name] = [(row["new_capture"], row["native_render_count"]) for row in rows]
    assert reads["q01"] == reads["q02"]
    return {"control_pngs": [len(t[1]) for t in old], "candidate_pngs": [len(t[1]) for t in b],
            "fresh_session_pngs": len(new[0][1]), "native_work": reads, "actual_vertex_edit": edit}


def main():
    plan = load(RT / "FORMAL_PLAN.json")
    marks = {v["id"]: v for v in load(RUN / "ADJUDICATION.json")["decisions"]}
    mapping = {(load(p)["slot"], load(p)["turn"]): p.stem for p in (RT / "blind_mapping").glob("r*.json")}
    thread_ids, turns = set(), []
    counts = {a: Counter() for a in "AB"}
    catalog = None
    for spec in plan["slots"]:
        slot = RUN / spec["id"]
        c = counts[spec["arm"]]
        visible = {s["name"]: s["tools"] for s in load(slot/"APP_CATALOG.json")["data"] if s["tools"]}
        if catalog is None:
            catalog = visible
        assert visible == catalog
        frames, packets, native = list(received(slot)), stdio_packets(slot), native_calls(slot)
        origins, images = {}, defaultdict(set)
        submitted = [v for v in lines(slot / "app_protocol/TX.jsonl") if v.get("method") == "turn/start"]
        assert len(submitted) == (2 if spec["followup"] else 1)
        thread_id, = {q["params"]["threadId"] for q in submitted}
        assert thread_id not in thread_ids
        thread_ids.add(thread_id)
        for n, req in enumerate(submitted, 1):
            assert req["params"]["input"][0]["text"] == (spec["prompt"] if n == 1 else spec["followup"])
            bid = mapping[slot.name, n]
            turns.append(review_turn(slot, spec, n, bid, marks[bid], frames, packets, native, origins, images, c))
        assert not packets and not native
        protocol = slot / "app_protocol"
        for raw, clock in zip((protocol/"RX.jsonl").read_bytes().splitlines(keepends=True),
                              lines(protocol/"RX_TIMES.jsonl"), strict=True):
            assert len(raw) == clock["bytes"]
            o = json.loads(raw)
            item = o.get("params", {}).get("item", {})
            if o.get("method") == "item/completed" and item.get("server") in {"human_eye", "eye_observation"}:
                c["business_completion_frame_bytes"] += len(raw)
        usage = [row["params"]["tokenUsage"]["total"] for _, row in frames if row.get("method") == "thread/tokenUsage/updated"][-1]
        c.update({k: usage[k] for k in ("inputTokens", "cachedInputTokens", "outputTokens")})
        for p in slot.rglob("MEASURED_PROCESSING.json"):
            work = load(p)
            c["new_captures"] += int(work["new_capture"])
            c["renders"] += work["native_render_count"]
        for p in slot.rglob("STATE_019.json"):
            state = load(p)
            c["fresh_state_records"] += 1
            c["state_snapshot_ns"] += sum(state["state_stamp_snapshot_ns"])
            c["state_finalize_ns"] += state["state_stamp_finalize_ns"]
        close = load(slot / "RESULT.json")
        c["slot_wall_ns"] += close["ended_ns"] - close["began_ns"]
        assert close["app_close"]["readers_joined"] and not close["app_close"]["pids"]
        assert close["app_close"]["exit_code"] == close["gui_close"]["exit_code"] == 0
        assert close["gui_close"]["process_reaped"] and not close["gui_close"]["released_port"]["any_listener"]
    pairs = defaultdict(dict)
    for t in turns:
        t["condition"] = plan["condition_by_case_private"][t["case"]]
        pairs[t["family"], t["condition"], t["turn"]][t["arm"]] = t
    summary = {}
    for family in ("richie", "yunhex"):
        matched = [ab for (name, _, n), ab in pairs.items() if name == family and n == 1
                   and all(t["final_s"] is not None for t in ab.values())]
        gain = [x["A"]["complete_s"] - x["B"]["complete_s"] for x in matched]
        full = [sum(t["first_all_layers"] for t in turns if t["family"] == family and t["turn"] == 1 and t["arm"] == arm) for arm in "AB"]
        assert len(matched) == 5
        summary[family] = {"A_B_first_all_layers": full, "comparable_first_pairs": len(gain),
                           "earlier_complete": sum(d > 0 for d in gain), "median_complete_seconds_earlier": median(gain)}
    assert len(thread_ids) == 24 and len(turns) == 28 and all(t["first_correct"] for t in turns)
    assert len([t for t in turns if t["final_s"] is not None]) == 26
    print(counts, summary)
    assert sum(len(s) for s in catalog.values()) == 3
    output = {"families": summary, "totals": counts, "turns": turns, "redisplay_controls": lifecycle(),
              "verified_same_catalog": {s: list(v) for s, v in catalog.items()}}
    (HERE / "CLIENT.json").write_bytes((json.dumps(output, ensure_ascii=False, indent=2)+"\n").encode())


if __name__ == "__main__":
    main()
