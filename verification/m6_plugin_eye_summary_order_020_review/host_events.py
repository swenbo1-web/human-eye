"""Recover the control event identities and actual scene calls from both interrupted 019 slots."""

import json
from pathlib import Path

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/runtime/formal_001")
KEY = {"list_mcp_resources": "resources", "list_mcp_resource_templates": "resourceTemplates"}


def read(path):
    return json.loads(path.read_bytes())


def recovered(name):
    slot = ROOT / name
    turn = read(slot / "turn_1/TURN.json")
    folder = slot / "app_protocol"
    raw = (folder / "RX.jsonl").read_bytes().splitlines(keepends=True)
    ticks = (folder / "RX_TIMES.jsonl").read_bytes().splitlines()
    pending, empty, scene = {}, [], []
    offset, peak = 0, 0
    thread = None
    terminal = None
    for frame, timing in zip(raw, ticks, strict=True):
        rec, tick = json.loads(frame), json.loads(timing)
        assert (offset, len(frame)) == (tick["offset"], tick["bytes"])
        offset += len(frame)
        method, params = rec.get("method"), rec.get("params", {})
        if method == "turn/completed" and params["turn"]["id"] == turn["turn_id"]:
            terminal = params["turn"]["status"]
        if params.get("turnId") != turn["turn_id"]:
            continue
        item = params.get("item", {})
        if item.get("type") != "mcpToolCall":
            continue
        if thread is None:
            thread = params["threadId"]
        assert thread == params["threadId"]
        if item["server"] != "codex":
            if method == "item/completed":
                scene.append(item["id"])
            continue
        key = (thread, turn["turn_id"], item["id"], item["server"], item["tool"])
        assert item["tool"] in KEY and item["arguments"] == {}
        if method == "item/started":
            assert key not in pending and item["result"] is None
            pending[key] = tick["at_ns"]
            peak = max(peak, len(pending))
        elif method == "item/completed":
            began = pending.pop(key)
            result = item["result"]
            block, = result["content"]
            assert item["status"] == "completed" and block["type"] == "text"
            assert json.loads(block["text"]) == {KEY[item["tool"]]: []} and result["structuredContent"] is None
            empty.append({"method": item["tool"], "item": item["id"], "began_ns": began, "ended_ns": tick["at_ns"]})
    ids = set()
    for file in slot.glob("*_wire/*/IN.jsonl"):
        for line in file.read_bytes().splitlines():
            cmd = json.loads(line)
            if cmd.get("method") == "tools/call":
                ids.add(cmd["params"]["_meta"]["callId"])
    assert ids == set(scene) and ids.isdisjoint(v["item"] for v in empty)
    assert not pending and peak == 2 and len(empty) == 2 and terminal == "interrupted"
    return {"turn": turn["turn_id"], "thread": thread, "host_empty_responses": empty,
            "max_overlapping_pending": peak, "scene_calls_on_wire": len(ids), "actual_019_end": terminal}


if __name__ == "__main__":
    result = {name: recovered(name) for name in ("s21", "s23")}
    target = Path(__file__).with_name("HOST_EVENTS.json")
    target.write_bytes((json.dumps(result, indent=2) + "\n").encode())
    print({name: record["scene_calls_on_wire"] for name, record in result.items()})
