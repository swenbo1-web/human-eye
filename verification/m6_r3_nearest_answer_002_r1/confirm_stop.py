"""Confirm the R1 stop directly from the app-server wire and owned relay records."""
import json

from freeze import RAW, file_pin, read, save, verify

DENIAL = "MCP tool call requires approval, but approval policy is never"
PREFLIGHT = RAW / "runtime/preflight_001"
GATE = RAW / "R1_GATE.json"


def require(predicate, description):
    if not predicate:
        raise ValueError(description)


def confirm_stop():
    sealed_path = PREFLIGHT / "SEALED_ANSWERS.json"
    sealed = read(sealed_path)
    require(sealed["phase"] == "preflight" and sealed["qualification_pass"] is False
            and sealed["model_sessions_started"] == sealed["model_turn_requests"] == 1
            and sealed["unrun"] == ["p02"] and not sealed["scores_accessed"], "unexpected stage")
    ref, = sealed["slots"]
    require(ref["slot"] == "p01" and ref["turn_requests"] == 1, "unexpected consumed slot")
    cell_path = verify(ref["result"])["path"]
    cell = read(cell_path)
    turn_path = PREFLIGHT / "p01/turn_1/TURN.json"
    turn = read(turn_path)
    require(cell["thread_id"] and turn["turn_id"] and turn["final_ns"] > turn["posted_ns"], "turn identity")
    config = cell["effective"]
    features = config["features"]
    require(config["approval_policy"] == "never" and config["sandbox_mode"] == "read-only"
            and features["code_mode_host"] and not features["code_mode"]
            and not features["shell_tool"], "isolated setting changed")

    leaf = PREFLIGHT / "p01"
    rx_path = leaf / "app_protocol/RX.jsonl"
    complete = []
    for raw in rx_path.read_bytes().splitlines():
        event = json.loads(raw)
        params = event.get("params", {})
        item = params.get("item", {})
        if (event.get("method") == "item/completed" and params.get("threadId") == cell["thread_id"]
                and params.get("turnId") == turn["turn_id"] and item.get("type") == "mcpToolCall"):
            complete.append({"item_id": item["id"], "server": item["server"], "tool": item["tool"],
                             "status": item["status"], "returned_result": item["result"] is not None,
                             "duration_ms": item["durationMs"], "error": (item.get("error") or {}).get("message")})
    require([x["tool"] for x in complete] == ["human_eye_scene_observe", "human_eye_scene_observe",
                                               "get_scene_info"], "unexpected app-level tool sequence")
    require(all(x["server"] == "current_scene" and x["status"] == "failed"
                and x["error"] == DENIAL and not x["returned_result"] and x["duration_ms"] == 0
                for x in complete), "the actual app-server wire does not establish the approval failure")
    relay_paths = sorted(leaf.glob("scene_link_*"))
    timings = [p for r in relay_paths for p in r.glob("rpc_*/TIMING.json")]
    require(relay_paths and timings, "no relay evidence")
    observed = [p for p in timings if read(p)["method"] == "tools/call"]
    require(not observed and not turn.get("relay_calls_this_turn"), "a call reached the relay")
    require(cell["geometry_unchanged"] and cell["GUI_closed"]["status"] == "pass"
            and not cell["app_closed"]["forced"] and not cell["app_closed"]["pids"],
            "owned resources did not close normally")
    require(not (PREFLIGHT / "p02").exists() and not (RAW / "runtime/formal_001").exists(),
            "slots exist beyond the deterministic blocker")
    final_path = leaf / "turn_1/FINAL.txt"
    return save(GATE, {
        "decision": "stop_before_B_preflight_and_all_formal_slots",
        "reason": "approval policy rejected existing scoped MCP before all relay delivery",
        "A_preflight_model_sessions": 1, "B_preflight_model_sessions": 0, "formal_sessions": 0,
        "terminal_application_tool_events": complete, "actual_relay_tool_requests": 0,
        "same_quality_full_tasks_comparable": 0, "B_and_formal_slots_unrun": True,
        "owned_geometry_unchanged": True, "owned_GUI_and_app_reaped": True,
        "unchanged_prior_002_qualification_applies_to_ordinary_tool_layer": True,
        "evidence": [file_pin(p) for p in (sealed_path, cell_path, rx_path, turn_path, final_path)],
    })


if __name__ == "__main__":
    print(confirm_stop())

