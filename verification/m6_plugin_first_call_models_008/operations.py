"""Cross-check actual submissions, settings, resource closure and costs from sealed source wires."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seal import RAW, pin, read, save


FORMAL = RAW / "runtime/formal_001"
PLAN = RAW / "inputs/PLAN.json"
ACTIVATION = RAW.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer/live_001/RESULT.json"
TOOLS = RAW.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer/live_001/VISIBLE_CATALOG.json"
ISSUE = "surface_nearest query accepts only mode and optionally one object selector"
TOKEN_KEYS = ("totalTokens", "inputTokens", "cachedInputTokens", "cacheWriteInputTokens",
              "outputTokens", "reasoningOutputTokens")


def evidence(ref):
    path = Path(ref["path"])
    assert pin(path) == ref, path
    return read(path)


def frames(path):
    return [json.loads(blob) for blob in path.read_bytes().splitlines()] if path.is_file() else []


def portable(effective):
    output = deepcopy(effective)
    output.pop("model")
    output.pop("managed")
    output["server"]["args"].pop()
    output["server"].pop("cwd")
    return output


def normalized_launch(folder):
    command = read(folder / "app_protocol/COMMAND.json")
    assert command[1] == "--cd" and Path(command[2]).resolve() == (folder / "work").resolve()
    assert command[-3:] == ["app-server", "--listen", "stdio://"]
    assert all(item == "-c" for item in command[3:-3:2])
    flags = dict(arg.split("=", 1) for arg in command[4:-3:2])
    assert len(flags) == len(command[4:-3:2])
    model = json.loads(flags.pop("model"))
    for file in ("work", "LIVE_SERVICE.json"):
        escaped = str(folder / file).replace(chr(92), chr(92) * 2)
        assert escaped in flags["mcp_servers.current_scene"]
        flags["mcp_servers.current_scene"] = flags["mcp_servers.current_scene"].replace(escaped, "SLOT/" + file)
    return model, command[0], flags


def verify_case(actual, spec, scope, settings, catalog):
    receipt = evidence(actual["receipt"])
    folder = Path(actual["receipt"]["path"]).parent
    incoming = frames(folder / "app_protocol/RX.jsonl")
    transmitted = frames(folder / "app_protocol/TX.jsonl")
    prompts = [m["params"] for m in transmitted if m.get("method") == "turn/start"]
    assert len(prompts) == actual["science_invocations"] <= 1
    details = {"receipt": actual["receipt"], "submissions": len(prompts),
               "status": actual["status"], "all_attempts_ns": 0, "usage": None}
    attempt_calls = 0
    for ref in actual["attempts"]:
        attempt = evidence(ref)
        path = Path(ref["path"]).parent
        original_tx = frames(path / "app_protocol/TX.jsonl")
        attempt_calls += sum(m.get("method") == "turn/start" for m in original_tx)
        details["all_attempts_ns"] += attempt["wall_ns"]
    assert attempt_calls == len(prompts), actual["slot"]
    if not prompts:
        return details
    p, = prompts
    model, binary, flags = normalized_launch(folder)
    _, original_binary, original_flags = normalized_launch(ACTIVATION.parent)
    assert model == actual["model"] and binary == original_binary and flags == original_flags
    assert p["input"] == [{"type": "text", "text": spec["prompt"], "text_elements": []}]
    assert p["model"] == receipt["effective"]["model"] == receipt["thread_model"] == actual["model"]
    assert p["effort"] == receipt["model_reasoning_effort"] == "medium"
    assert not list((folder / "work").iterdir()) and scope["serviceTier"] == receipt["service_tier"]
    assert scope["modelProvider"] == receipt["model_provider"] and portable(receipt["effective"]) == settings
    assert evidence(receipt["catalog"]) == catalog
    close = receipt["app_closed"]
    gui = receipt["GUI_closed"]
    bindings = evidence(receipt["call_evidence"]) if "call_evidence" in receipt else {}
    assert not bindings.get("write_events") and not (folder / "STATE.json").exists()
    assert close["exit_code"] == 0 and close["readers_joined"] and not close["pids"] and not close["forced"]
    assert gui["exit_code"] == 0 and gui["process_reaped"] and not gui["released_port"]["any_listener"]
    assert receipt["geometry_unchanged"]
    turns = receipt.get("turns", [])
    turn = turns[0] if turns else {}
    changes = [m["method"] for m in incoming if
               (str(m.get("method", "")).startswith("model/") or "serviceTier" in str(m.get("method", "")))
               and (m.get("params") or {}).get("turnId") in (None, turn.get("turn_id"))]
    usage_rows = [m["params"]["tokenUsage"]["total"] for m in incoming
                  if m.get("method") == "thread/tokenUsage/updated"
                  and m["params"]["threadId"] == receipt["thread_id"]
                  and m["params"]["turnId"] == turn.get("turn_id")]
    usage = usage_rows[-1] if usage_rows else None
    if usage is not None:
        assert usage["inputTokens"] + usage["outputTokens"] == usage["totalTokens"]
        assert 0 <= usage["cachedInputTokens"] <= usage["inputTokens"]
    rolling = []
    for m in incoming:
        if m.get("method") == "account/rateLimits/updated":
            caps = m["params"]["rateLimits"]
            if caps.get("primary") is not None:
                rolling.append(caps["primary"]["usedPercent"])
    issue_count = 0
    for call in bindings.get("calls", ()):
        issue_count += any(ISSUE in link["body"].get("error", "") for link in call["body_trace_pairs"])
    return {**details, "usage": usage, "thread": receipt["thread_id"], "first_model": receipt["thread_model"],
            "tier": receipt["service_tier"], "provider": receipt["model_provider"], "model_events": changes,
            "rolling_account_used_percent": rolling, "scene_tool_attempts": bindings.get("started_attempt_count"),
            "nested_focal_parameter_errors": issue_count, "startup_to_ready_ns": receipt["ready_ns"] - receipt["began_ns"],
            "full_wall_ns": receipt["wall_ns"],
            "startup_gui_ns": receipt["GUI_ready_ns"] - receipt["began_ns"],
            "startup_app_and_catalog_after_gui_ns": receipt["ready_ns"] - receipt["GUI_ready_ns"],
            "terminal_until_full_cleanup_ns": (receipt["ended_ns"] - turn["turn_terminal_ns"]
                                               if "turn_terminal_ns" in turn else None),
            "app_close_ns": close["closed_ns"] - close["began_ns"],
            "GUI_close_ns": gui["elapsed_ns"], "request_failures": receipt["failures"]}


def main():
    planned = read(PLAN)
    terminal = read(FORMAL / "RESULT.json")
    original = read(ACTIVATION)
    original_thread = read(ACTIVATION.with_name("THREAD_START.json"))
    settings = portable(original["effective"])
    catalog = read(TOOLS)
    rows = []
    for row, actual in zip(planned["slots"], terminal["slots"], strict=True):
        assert all(actual[k] == row[k] for k in ("slot", "group", "position", "case_id", "model"))
        details = verify_case(actual, planned["cases"][row["case_id"]], original_thread, settings, catalog) \
            if actual["receipt"] else {"status": actual["status"], "submissions": 0, "usage": None}
        rows.append({**row, **details})
    ids = [row["thread"] for row in rows if "thread" in row]
    assert len(set(ids)) == len(ids)
    assert len(rows) == 18 and sum(row["submissions"] for row in rows) == terminal["submitted"]
    totals = dict.fromkeys(TOKEN_KEYS, 0)
    model_cost = {}
    for model in dict.fromkeys(row["model"] for row in rows):
        cohort = [row for row in rows if row["model"] == model]
        usage = [row["usage"] for row in cohort if row["usage"] is not None]
        costs = {key: sum(row.get(key, 0) for row in usage) for key in TOKEN_KEYS}
        for key in totals:
            totals[key] += costs[key]
        setup = [row["startup_to_ready_ns"] for row in cohort if "startup_to_ready_ns" in row]
        complete = [row["full_wall_ns"] for row in cohort if "full_wall_ns" in row]
        model_cost[model] = {"usage": costs, "usage_receipts": len(usage), "submissions": sum(
            row["submissions"] for row in cohort), "pre_prompt_median_ns": median(setup) if setup else None,
            "slot_full_median_ns": median(complete) if complete else None,
            "nested_focal_parameter_errors": sum(row.get("nested_focal_parameter_errors", 0) for row in cohort)}
    periods = [v for row in rows for v in row.get("rolling_account_used_percent", []) if v is not None]
    result = {"status": "pass", "terminal": pin(FORMAL / "RESULT.json"), "submitted": terminal["submitted"],
              "headline": dict(Counter(row["status"] for row in rows)), "fixed_policy_and_geometry_verified": True,
              "startup_and_teardown_audit": rows, "totals": totals, "by_model": model_cost,
              "whole_formal_ns": terminal["ended_ns"] - terminal["started_ns"],
              "sampled_rolling_account_used_percent": [min(periods), max(periods)] if periods else None,
              "paid_api_calls": 0, "provider_cost": "not observed by the client"}
    print(save(RAW / "OPERATIONS.json", result))


if __name__ == "__main__":
    main()
