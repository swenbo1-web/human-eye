"""Replay the four original sealed request streams; no host, scene, or model starts."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path

from counter054_r1 import app_execution, relay_identity, require

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054")
OUTPUT = ROOT.with_name(ROOT.name + "-R1") / "counter"
SLOTS = ("s01", "s02", "s03", "s04")


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as source:
        return {"path": str(path.resolve()), "sha256": file_digest(source, "sha256").hexdigest(), "bytes": path.stat().st_size}


def write(path, item):
    with path.open("x", encoding="utf8", newline="\n") as output:
        json.dump(item, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")


def location(slot):
    return ROOT / "formal" / ("formal_remaining_001" if slot == "s04" else "formal_001") / slot


def frames(path):
    offset = 0
    for data in path.read_bytes().splitlines(keepends=True):
        require(data.endswith(b"\n"), "truncated_original_frame")
        yield offset, data, json.loads(data)
        offset += len(data)


def replay(slot, sealed):
    leaf = location(slot)
    sources = {}

    def source(name):
        path = leaf / name
        relative = path.relative_to(ROOT).as_posix()
        actual = pin(path)
        require(sealed[relative] == {**actual, "relative": relative}, "historical_source_changed")
        sources[name] = actual
        return path

    budget = read(source("BUDGET.json"))
    turn = read(source("turn_1/TURN.json"))
    setup = read(source("RESULT.json"))
    data = frames(source("app_protocol/RX.jsonl"))
    clock = [row for _, _, row in frames(source("app_protocol/RX_TIMES.jsonl"))]
    app = {}
    for stamp, (offset, raw, frame) in zip(clock, data, strict=True):
        require(stamp["offset"] == offset and stamp["bytes"] == len(raw), "original_app_clock_not_aligned")
        identity = app_execution(frame)
        if identity is None:
            continue
        execution, thread, turn_id, tool, kind, status = identity
        require(thread == setup["opened"]["thread_id"] and turn_id == turn["turn_id"], "wrong_original_exec_scope")
        record = app.setdefault(execution, {"execution_id": execution, "ordinal": len(app)+1, "tool": tool})
        require(record["tool"] == tool and kind not in record, "ambiguous_original_app_execution")
        record[kind] = {"observed_ns": stamp["at_ns"], "status": status, "offset": offset, "sha256": sha256(raw).hexdigest()}
    receipts = {row["sha256"]: row for row in budget["requests"]}
    provider = {}
    for file in sorted((leaf / "service_wire").glob("*/IN.jsonl")):
        channel = file.parent.name
        returned = {frame["id"]: (offset, raw, frame) for offset, raw, frame in frames(source(f"service_wire/{channel}/OUT.jsonl"))
                    if "id" in frame and "method" not in frame}
        for offset, raw, frame in frames(source(f"service_wire/{channel}/IN.jsonl")):
            if frame.get("method") != "tools/call":
                continue
            execution, thread, turn_id, group = relay_identity(frame)
            require(thread == setup["opened"]["thread_id"] and turn_id == turn["turn_id"] and execution not in provider,
                    "ambiguous_original_provider_execution")
            billed = receipts.pop(sha256(raw).hexdigest())
            require(billed["wrapper_pid"] == int(channel), "original_wire_and_ledger_disagree")
            matched = returned.get(frame["id"])
            result = None
            if matched is not None:
                at, data, reply = matched
                text = next((x["text"] for x in reply["result"]["content"] if x["type"] == "text"), "")
                result = {"offset": at, "sha256": sha256(data).hexdigest(), "is_error": reply["result"]["isError"],
                          "triangle_limit": "source_region_world_box_triangle_limit" in text}
            provider[execution] = {"request_offset": offset, "request_sha256": billed["sha256"], "model_group_id": group,
                                   "request_id": frame["id"], "ledger": billed, "reply": result}
    require(not receipts, "original_attempt_not_reconciled")
    outcome = []
    for key in dict.fromkeys([*app, *provider]):
        evidence = {**app.get(key, {"execution_id": key}), "provider": provider.get(key)}
        if key in app and key in provider:
            start = app[key]["item/started"]["observed_ns"]
            expected = provider[key]["ledger"]
            require(app[key]["tool"] == expected["tool"], "app_and_provider_tool_differ")
            evidence.update(provider_decision_minus_app_start_ns=expected["decided_ns"] - start,
                            provider_dispatch_minus_app_start_ns=None if expected["wire_sent_ns"] is None
                            else expected["wire_sent_ns"] - start)
        outcome.append(evidence)
    require(len(outcome) == {"s01": 8, "s02": 9, "s03": 7, "s04": 7}[slot], "original_denominator_disagrees")
    groups = {}
    for item in provider.values():
        group = item["model_group_id"]
        if group:
            groups[group] = groups.get(group, 0) + 1
    clocks = [row["provider_dispatch_minus_app_start_ns"] for row in outcome
              if row.get("provider_dispatch_minus_app_start_ns") is not None]
    return {"attempt_count": len(outcome), "app_only_ids": sorted(app.keys() - provider.keys()),
            "provider_only_ids": sorted(provider.keys() - app.keys()), "largest_model_group": max(groups.values()),
            "earliest_decision_minus_app_start_ns": min(row["provider_decision_minus_app_start_ns"] for row in outcome),
            "earliest_dispatch_minus_app_start_ns": min(clocks), "attempts": outcome, "source": sources,
            "original_time_origin_ns": budget["gate"]["begin_ns"], "original_posted_ns": turn["posted_ns"],
            "original_deadline_ns": budget["gate"]["deadline_ns"]}


def run(output):
    path = ROOT / "RAW_INVENTORY.json"
    index = read(Path(__file__).resolve().parents[1] / "m6_plugin_refine_readonly_model_review_054/EVIDENCE.json")
    require(pin(path) == index["inventory"], "original_inventory_changed")
    sealed = {item["relative"]: item for item in read(path)["files"]}
    report = {slot: replay(slot, sealed) for slot in SLOTS}
    error, = [row for row in report["s03"]["attempts"] if (((row["provider"] or {}).get("reply") or {}).get("triangle_limit"))]
    require(error["item/completed"]["status"] == "failed" and error["provider"]["reply"]["is_error"]
            and error["provider"]["ledger"]["wire_sent_ns"] and error["provider"]["ledger"]["wire_returned_ns"],
            "s03_business_error_must_bind_once_across_both_sides")
    output.parent.mkdir(parents=True, exist_ok=True)
    write(output, {"status": "pass", "source_inventory": pin(path), "slots": report,
                   "s03_one_actual_error": error["execution_id"], "model_turns_started": 0, "blender_started": 0})
    return pin(output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=OUTPUT / "ORIGINAL_FOUR_REPLAY.json")
    args = cli.parse_args()
    print(json.dumps(run(args.output)))
