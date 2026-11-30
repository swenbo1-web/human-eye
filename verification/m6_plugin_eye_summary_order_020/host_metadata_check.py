"""Replay the two original interruptions and exercise the narrow guard offline."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from host_metadata import HostMetadataError, HostMetadataGuard

RAW = Path("D:/HumanEye/runs")
SOURCE = RAW / "M6-PLUGIN-EYE-FIRST-REPLY-019/runtime/formal_001/HOST_METADATA_CONTROLS_019.json"
SOURCE_SHA256 = "bc305267a41f099ad6f20ca39a843ed0b3564c0e12c20d379af3495cfd578ef4"
UNAUTHORIZED = RAW / "M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/wind/runtime/formal_001/wind_s01/app_protocol/RX.jsonl"
EXPECTED = {"s21": 5, "s23": 13}


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": sha256(data).hexdigest()}


def qualified(expected):
    path = Path(expected["path"])
    assert pin(path) == expected
    return path


def timed(path):
    clocks = path.with_name("RX_TIMES.jsonl")
    raw = path.read_bytes()
    cursor = 0
    for pin_line in clocks.read_bytes().splitlines():
        stamp = json.loads(pin_line)
        assert stamp["offset"] == cursor
        cursor += stamp["bytes"]
        part = raw[stamp["offset"]:cursor]
        assert len(part) == stamp["bytes"]
        yield {**stamp, "sha256": sha256(part).hexdigest()}, json.loads(part)
    assert cursor == len(raw)


def known_allowlist(catalog):
    allowed = {name: set(tools) for name, tools in catalog.items()}
    assert allowed == {"eye_observation": {"observe_eye_region"},
                       "human_eye": {"human_eye_surface_nearest", "human_eye_connection_status"}}
    return allowed


def business_allowed(allowed, frame):
    item = frame["params"]["item"]
    return item["tool"] in allowed.get(item["server"], set())


def observe(guard, packet, scope, stamp=None):
    return guard.consume(packet["method"], packet["params"], *scope, at_ns=stamp)


def captured_case(row):
    leaf = read(qualified(row["runtime"]))
    controller = read(qualified(row["controller_turn"]))
    downstream = read(qualified(row["business_budget"]))
    actual_app = qualified(row["app_output"])
    actual_tx = qualified(row["app_input"])
    catalog_path = qualified(leaf["opened"]["catalog"])
    allowed = known_allowlist(read(catalog_path))
    tx = [json.loads(line) for line in actual_tx.read_bytes().splitlines()]
    submitted, = [msg for msg in tx if msg.get("method") == "turn/start"]
    assert controller["request_id"] == submitted["id"]
    scope = (submitted["params"]["threadId"], controller["turn_id"])
    assert scope[0] == leaf["opened"]["thread_id"]
    first_deadline = downstream["gate"]["deadline_ns"]
    assert downstream["gate"]["cap"] == 30 and first_deadline == controller["budget_deadline_ns"]
    assert first_deadline - downstream["gate"]["begin_ns"] == 540_000_000_000
    guard = HostMetadataGuard()
    old_denial = None
    business = {}
    source_bound = {}
    examples = {}
    terminal = None
    found_ack = False
    for stamp, wire in timed(actual_app):
        method = wire.get("method")
        params = wire.get("params") or {}
        if wire.get("id") == submitted["id"]:
            assert wire["result"]["turn"]["id"] == scope[1] and stamp["at_ns"] == controller["ack_ns"]
            found_ack = True
        if method in {"item/started", "item/completed"} and params["item"]["type"] == "mcpToolCall":
            assert found_ack and params["threadId"] == scope[0] and params["turnId"] == scope[1]
            assert stamp["at_ns"] < first_deadline
            item = params["item"]
            old = business_allowed(allowed, wire)
            if not old and old_denial is None:
                old_denial = {"frame": stamp, "server": item["server"], "tool": item["tool"]}
            if observe(guard, wire, scope, stamp["at_ns"]):
                assert not old
                source_bound[(item["id"], method)] = stamp
                examples[(item["tool"], method)] = deepcopy(wire)
                continue
            assert old
            business.setdefault(item["id"], {})[method] = stamp
            examples.setdefault(("business", method), deepcopy(wire))
        elif method == "turn/completed":
            assert found_ack and params["threadId"] == scope[0] and params["turn"]["id"] == scope[1]
            guard.require_complete()
            terminal = {"frame": stamp, "state": params["turn"]["status"]}
    assert old_denial["server"] == "codex" and terminal["state"] == "interrupted"
    assert terminal["frame"] == row["original_terminal"]["frame"]
    assert "MCP call escaped the approved read-only list" in controller["failure"]
    assert next(x for x in tx if x.get("method") == "turn/interrupt")["params"]["turnId"] == scope[1]
    assert len(business) == row["planned_calls_returned"] == EXPECTED[row["slot"]]
    assert len(business) == downstream["admitted"] == downstream["forwarded"] == downstream["returned"]
    assert downstream["budget_rejects"] == 0
    original_items = row["original_planned_tool_items"]
    assert set(business) == {i["item_id"] for i in original_items}
    for item in original_items:
        assert business[item["item_id"]] == {"item/started": item["begin"], "item/completed": item["end"]}
    for meta in row["actual_host_metadata_items"]:
        assert source_bound[(meta["item_id"], "item/started")] == meta["item/started"]["frame"]
        assert source_bound[(meta["item_id"], "item/completed")] == meta["item/completed"]["frame"]
    for stream in row["actual_relay_methods"]:
        path = qualified(stream["receipt"])
        body = [json.loads(line) for line in path.read_bytes().splitlines()]
        assert not any(x.get("method") == "tools/call" and x["params"]["name"] != "observe_eye_region" for x in body)
    assert sum(stream["requests_by_method"].get("tools/call", 0) for stream in row["actual_relay_methods"]) == len(business)
    assert row["no_scene_reads_for_the_two_metadata_items"] and row["owned_app_and_gui_closed"]
    receipt = guard.receipt()
    assert receipt["completed_items"] == 2 and receipt["terminal_checked"] and not receipt["pending_items"]
    report = {"slot": row["slot"], "input_runtime": row["runtime"], "raw_app": row["app_output"],
            "original_guard_first_denial": old_denial, "original_terminal": terminal,
            "recognized_host_event_frames": [{"item_id": item_id, "method": method, "frame": proof}
                                             for (item_id, method), proof in source_bound.items()],
            "host_receipt": receipt, "original_business_replies_retained": len(business),
            "unchanged_budget": row["business_budget"], "configured_business_cap": downstream["gate"]["cap"],
            "absolute_deadline_ns": first_deadline, "metadata_business_forwardings": 0}
    return report, scope, examples


def handoff(cases):
    replay = []
    seed = None
    for row in cases:
        item,scope,packets = captured_case(row)
        replay.append(item)
        if seed is None:
            seed = scope, packets
    assert {r["slot"] for r in replay} == set(EXPECTED)
    return replay, seed


def proof_of_existing_unapproved_source(allowed):
    raw = UNAUTHORIZED.read_bytes()
    offset = 0
    for line in raw.splitlines(keepends=True):
        packet = json.loads(line)
        params = packet.get("params") or {}
        i = params.get("item") or {}
        if (packet.get("method") == "item/started" and i.get("server") == "blender_native"
                and i.get("tool") == "execute_blender_code"):
            scope = params["threadId"], params["turnId"]
            assert not observe(HostMetadataGuard(), packet, scope) and not business_allowed(allowed, packet)
            return {"source": pin(UNAUTHORIZED), "frame": {"offset": offset, "bytes": len(line),
                    "sha256": sha256(line).hexdigest()}, "server": i["server"], "tool": i["tool"],
                    "ordinary_gate_would_deny": True}
        offset += len(line)
    raise AssertionError("expected observed non-approved tool call")


def controls(scope, packets):
    kind = "list_mcp_resources"
    start = packets[(kind, "item/started")]
    done = packets[(kind, "item/completed")]
    other = "list_mcp_resource_templates"
    results = []
    allowed = {"eye_observation": {"observe_eye_region"},
               "human_eye": {"human_eye_surface_nearest", "human_eye_connection_status"}}

    def mutate(data, property, value):
        out = deepcopy(data)
        out["params"]["item"][property] = value
        return out

    def rejects(label, error, fn):
        try:
            fn()
        except HostMetadataError as received:
            assert str(received) == error
            results.append({"control": label, "expected_error": error})
        else:
            raise AssertionError(f"missing rejection: {label}")

    def outside(label, packet):
        assert not observe(HostMetadataGuard(), packet, scope)
        assert not business_allowed(allowed, packet)
        results.append({"control": label, "not_host_classified": True, "ordinary_gate_would_deny": True})

    def with_start():
        guard = HostMetadataGuard()
        assert observe(guard, start, scope, 100)
        return guard

    outside("same_name_other_server", mutate(start, "server", "foreign"))
    outside("another_codex_method_still_denied", mutate(start, "tool", "read_mcp_resource"))
    forged = deepcopy(start)
    forged["method"] = "item/updated"
    assert not observe(HostMetadataGuard(), forged, scope)
    results.append({"control": "only_actual_item_lifecycle_methods", "not_host_classified": True})
    for prop,payload in (("appContext",{}),("pluginId","external"),("readOnlyHint",True),
                         ("arguments",{"server":"eye_observation"}),("arguments",[]),
                         ("type","dynamicToolCall"),("error","source_changed")):
        rejects(f"wrong_source_or_argument_{prop}_{type(payload).__name__}", "invalid_host_metadata_source_or_arguments",
                lambda p=prop,v=payload: observe(HostMetadataGuard(), mutate(start,p,v),scope))
    rejects("unknown_active_turn", "host_metadata_turn_not_bound",
            lambda: observe(HostMetadataGuard(), start,(scope[0],None)))
    rejects("other_thread", "host_metadata_turn_not_bound",
            lambda: observe(HostMetadataGuard(), start,("different-thread",scope[1])))
    rejects("other_turn", "host_metadata_turn_not_bound",
            lambda: observe(HostMetadataGuard(), start,(scope[0],"different-turn")))
    rejects("after_unmatched_completion", "host_metadata_completion_has_no_matching_start",
            lambda: observe(HostMetadataGuard(), done,scope))
    rejects("completion_inverted_clock", "host_metadata_completion_precedes_start",
            lambda: observe(with_start(), done,scope,99))
    rejects("completion_wrong_tool_same_id", "host_metadata_completion_has_no_matching_start",
            lambda: observe(with_start(), mutate(done, "tool", other),scope,101))
    rejects("duplicate_start", "duplicate_host_metadata_start", lambda: observe(with_start(), start,scope,111))
    rejects("uncompleted_start_at_terminal", "host_metadata_pending_at_terminal", lambda: with_start().require_complete())
    finish=with_start()
    assert observe(finish, done,scope,101)
    rejects("duplicate_completion", "host_metadata_completion_has_no_matching_start",
            lambda: observe(finish, done,scope,102))
    finish.require_complete()
    rejects("metadata_after_terminal", "host_metadata_after_terminal",
            lambda: observe(finish, start,scope,103))
    for label,text,error in (("nonempty",'{"resources":[{"uri":"local-resource"}]}',"host_metadata_payload_not_the_empty_catalog"),
                             ("wrong_empty_key",'{"resourceTemplates":[]}',"host_metadata_payload_not_the_empty_catalog"),
                             ("duplicate_empty_keys",'{"resources":[],"resources":[]}',"duplicate_host_metadata_payload_key"),
                             ("extra_key",'{"resources":[],"other":[]}',"host_metadata_payload_not_the_empty_catalog")):
        payload = deepcopy(done["params"]["item"]["result"])
        payload["content"][0]["text"] = text
        guard = with_start()
        rejects(label,error,lambda g=guard,r=payload: observe(g, mutate(done,"result",r),scope,101))
        assert len(guard.receipt()["pending_items"]) == 1 and guard.receipt()["completed_items"] == 0
    payload = deepcopy(done["params"]["item"]["result"])
    payload["_meta"] = {"not_from_builtin": True}
    rejects("nonempty_result_metadata","invalid_host_metadata_result_envelope",
            lambda: observe(with_start(),mutate(done,"result",payload),scope,101))
    payload = deepcopy(done["params"]["item"]["result"])
    payload["content"].append({"type":"image","data":"unread"})
    rejects("unexpected_media","invalid_host_metadata_result_content",
            lambda: observe(with_start(),mutate(done,"result",payload),scope,101))
    payload = deepcopy(done["params"]["item"]["result"])
    payload["content"][0]["text"] = "{"
    rejects("malformed_metadata_json","invalid_host_metadata_json",
            lambda: observe(with_start(),mutate(done,"result",payload),scope,101))

    guard = HostMetadataGuard()
    arm = packets[("business", "item/started")]
    clock_events = [arm]*15 + [start,packets[(other,"item/started")],packets[(other,"item/completed")],done] + [arm]*16
    cap, deadline, forwarded, denied = 30, 200, 0, 0
    for at, packet in enumerate(clock_events,1):
        assert at < deadline
        if observe(guard,packet,scope,at):
            continue
        assert business_allowed(allowed,packet)
        if forwarded == cap:
            denied += 1
        else:
            forwarded += 1
    guard.require_complete()
    assert forwarded == 30 and denied == 1 and guard.receipt()["completed_items"] == 2
    results.append({"control":"business_cap_and_absolute_deadline_independent","forwarded":forwarded,
                    "ordinary_over_cap_refusals":denied,"unchanged_cap":cap,"unchanged_deadline_ns":deadline})
    return {"checks":results,"original_unapproved_for_020":proof_of_existing_unapproved_source(allowed)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    begin = perf_counter_ns()
    assert pin(SOURCE)["sha256"] == SOURCE_SHA256
    original = read(SOURCE)
    replay, seed = handoff(original["slots"])
    faults = controls(*seed)
    body = {"status": "pass", "original_trace_manifest": pin(SOURCE), "actual_replays": replay,
            "controls": faults, "new_app_blender_or_model_launches": 0,
            "elapsed_ns": perf_counter_ns()-begin}
    with args.out.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(body, stream, ensure_ascii=False, allow_nan=False, separators=(",",":"))
        stream.write("\n")
    print(pin(args.out))


if __name__ == "__main__":
    main()
