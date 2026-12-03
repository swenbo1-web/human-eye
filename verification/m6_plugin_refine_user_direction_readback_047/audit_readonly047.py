"""Independently check ordinary 047 wire, historical edit refusals and native invariants."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from host_provenance047 import check, load, pin, wire

ROOT = Path("D:/HumanEye/runs")
ORIGINAL_044 = ROOT / "M6-PLUGIN-REFINE-DIRECTION-SOURCE-045/RAW_044_COMPARISON_001.json"
LOCAL = "human_eye_local_refine"
OBSERVE = "human_eye_scene_observe"
READ_OPS = {"bind", "measure", "read_direction"}
NON_AUTHORITY_FIELDS = {"scope_ref", "visible_lift_plan_ref", "session_id"}


def verified(claim):
    path = Path(claim["path"])
    check(pin(path) == claim, "Source receipt was altered or replaced")
    return path


def native(artifact):
    with np.load(verified(artifact), allow_pickle=False) as zipped:
        check(set(zipped.files) == {"world", "local", "matrix", "triangles"}, "Native array schema changed")
        return {name: zipped[name] for name in zipped.files}


def validate_snapshots(leaf, admission, names, *, fresh_scope=False):
    states = {name: load(leaf / f"READBACK_{name}.json") for name in names}
    before = states["BEFORE"]
    check(before == admission["baseline"] and before["scope"] is None, "Native admission no longer matches before")
    initial = native(before["arrays"])
    previous_clock = before["sample_after_ns"]
    frozen_scope = states.get("BOUND", before)["scope"]
    for name in names:
        current = states[name]
        sample = native(current["arrays"])
        check(current["sample_after_ns"] >= previous_clock
              and current["probe"] == before["probe"] and current["delivery_files"] == [],
              "Readback changed shape keys, frame, original identity or delivery state")
        previous_clock = current["sample_after_ns"]
        for key, array in sample.items():
            check(array.shape == initial[key].shape and array.dtype == initial[key].dtype
                  and array.tobytes() == initial[key].tobytes(), f"Native {key} differs at {name}")
        if name != "BEFORE":
            if fresh_scope and name == names[-1]:
                scope = current["scope"]
                check(scope["scope_ref"] != frozen_scope["scope_ref"]
                      and {**scope, "scope_ref": frozen_scope["scope_ref"]} == frozen_scope,
                      "Fresh scope did not isolate the choice or changed other native state")
            else:
                check(current["scope"] == frozen_scope, "Reference, active draft or legal attempt count changed")
    if frozen_scope is not None:
        check(frozen_scope["preview_ref"] is None and frozen_scope["key_sha"] is None
              and frozen_scope["ordinary_attempts"] == 0, "Unexpected editable trial took place")
    check(len(initial["world"]) == 28318 and len(initial["triangles"]) == 51048,
          "Actual native readback is a different registered Wind fixture")
    return {name: {"receipt": pin(leaf / f"READBACK_{name}.json"), "arrays": state["arrays"],
                   "sample_after_ns": state["sample_after_ns"]} for name, state in states.items()}


def rpc_path(folder):
    outbound = {}
    inbound = {}
    for state, name in ((outbound, "TX.jsonl"), (inbound, "RX.jsonl")):
        for fingerprint, item in wire(folder / name):
            identifier = item.get("id")
            if identifier is None:
                continue
            check(identifier not in state, "Ordinary request ID duplicated")
            state[identifier] = (fingerprint, item)
    return outbound, inbound


def assert_normal_reads(leaf, admission, *, candidate, expect_archived_refusals):
    old_case = load(ORIGINAL_044)
    check(old_case["status"] == "pass" and set(old_case["case_rows"]) == {"s02", "s05"},
          "The historical direction contrast is incomplete")
    expected_old = old_case["case_rows"]
    for frozen in expected_old.values():
        tx = verified(frozen["raw"]["provider_tx"])
        exact = [(h, row) for h, row in wire(tx)
                 if row.get("method") == "tools/call" and row["id"] == frozen["envelope_id"]]
        check(len(exact) == 1 and exact[0][0]["sha256"] == frozen["wire_request_sha256"]
              and exact[0][1]["params"]["arguments"] == frozen["arguments"], "Historical receipt lost its actual source")
    containers = {}
    all_calls = {}
    for source in sorted(leaf.glob("*/TX.jsonl")):
        folder = source.parent
        tx, rx = rpc_path(folder)
        check(tx.keys() == rx.keys(), "Ordinary service lost or fabricated a response")
        init, = [ident for ident, (_, row) in tx.items() if row["method"] == "initialize"]
        handshake = rx[init][1]["result"]["_meta"]["human_eye"]
        check(handshake["production_mode"] and handshake["identity_check"]["compatible"]
              and handshake["source_sha256"] == admission["source"]["identity"]["source_sha256"],
              "Actual reply is not from the frozen ordinary production source")
        directory, = [ident for ident, (_, row) in tx.items() if row["method"] == "tools/list"]
        actual_tools = rx[directory][1]["result"]["tools"]
        report = leaf / f"TOOLS_{folder.name.upper()}.json"
        check(load(report) == actual_tools, "Captured normal directory differs from actual wire")
        named, = [tool for tool in actual_tools if tool["name"] == LOCAL]
        published = set(named["inputSchema"]["properties"]["op"]["enum"])
        if candidate:
            check(published == READ_OPS, "Candidate ordinary directory exposes a mutation")
        close = load(folder / "CLOSED.json")
        check(close["exit_code"] == 0 and close["reader_closed"] and not close["forced"],
              "Owned ordinary client or worker did not close")
        for ident, (txmark, req) in tx.items():
            if req["method"] != "tools/call":
                continue
            rxmark, response = rx[ident]
            clock_file = folder / f"{ident:03}_CLOCK.json"
            clock = load(clock_file)
            check(clock["start_ns"] <= clock["received_ns"] and
                  (clock["tx_bytes"], clock["rx_bytes"]) == (txmark["bytes"], rxmark["bytes"])
                  and not clock["client_response_deliberately_discarded"], "Ordinary raw request clock changed")
            params = req["params"]
            args = params["arguments"]
            (chunk,) = response["result"]["content"]
            check(chunk["type"] == "text", "047 ordinary reply must stay text-only")
            body = json.loads(chunk["text"])
            if params["name"] == LOCAL and args["op"] == "preview":
                check(expect_archived_refusals and response["result"]["isError"]
                      and "local_refine_direction_demo_read_only" in body.get("error", ""),
                      "A preview escaped the ordinary read-only boundary")
            elif params["name"] == LOCAL and args["op"] in READ_OPS:
                if args["op"] == "read_direction" and not response["result"]["isError"]:
                    check(body["read_only"] and body["writes"] == 0 and not body["execution_authority"]
                          and body["direction"] == ("surface_outward" if body["state"] == "outward" else None),
                          "Readback returned an unrelated editing action")
            else:
                check(params["name"] == OBSERVE and args["include_image"] is False,
                      "Unexpected use of a non-read-only ordinary route")
            all_calls[clock_file.resolve()] = {"tool": params["name"], "args": args, "body": body,
                           "is_error": response["result"]["isError"], "clock": pin(clock_file),
                           "synthetic_metadata": params.get("_meta"),
                           "txmark": txmark, "rxmark": rxmark, "clock_value": clock}
        containers[folder.name] = {"tx": pin(source), "rx": pin(folder / "RX.jsonl"), "close": pin(folder / "CLOSED.json")}
    check(bool(containers) and bool(all_calls), "No actual ordinary read-only connection was found")
    tags = {}
    for path in sorted(leaf.glob("*.json")):
        archived = load(path)
        if not isinstance(archived, dict) or not {"tool", "clock", "args", "body", "is_error"} <= archived.keys():
            continue
        raw = all_calls[verified(archived["clock"]).resolve()]
        check(all(raw[key] == value for key, value in archived.items()), "Named operation receipt differs from raw bytes")
        tags[path.stem] = {**raw, "archive": pin(path)}
    print_tags = []
    for name, old in expected_old.items():
        tag = f"DENY_044_{name.upper()}"
        if not expect_archived_refusals:
            check(tag not in tags, "Stock no-candidate arm performed an archived edit request")
            continue
        request = tags[tag]
        field, original = request["args"], old["arguments"]
        check(field.keys() == original.keys()
              and {key for key, val in field.items() if val != original[key]} <= NON_AUTHORITY_FIELDS
              and request["is_error"], "Actual historical contrast was translated into a different type of action")
        print_tags.append(tag)
    reported_edits = [item for item in all_calls.values() if item["tool"] == LOCAL and item["args"]["op"] == "preview"]
    check(len(reported_edits) == len(print_tags), "Extra write-directed call beyond the frozen contrast")
    oldest = min(x["clock_value"]["start_ns"] for x in all_calls.values())
    latest = max(x["clock_value"]["received_ns"] for x in all_calls.values())
    return containers, tags, oldest, latest


def original_call(tags, tag, state):
    row = tags[tag]
    check(not row["is_error"] and row["args"]["op"] == "read_direction" and row["body"]["state"] == state,
          f"Unexpected ordinary state at {tag}")
    return row["body"]


def no_choice_proof(tags):
    default = original_call(tags, "DIRECTION_UNDECIDED", "undecided")
    names = ["DIRECTION_UNDECIDED", "DIRECTION_SUBTLE", "DIRECTION_LIGHT", "IGNORE_CLIENT_DIRECTION_METADATA",
             "DIRECTION_AFTER_044_REPLAYS"]
    for name in names:
        reply = original_call(tags, name, "undecided")
        check(reply["event"] is None and reply["operation"] is None and reply["binding"] == default["binding"],
              f"A caller without human input was given a direction at {name}")
    check(tags["DIRECTION_SUBTLE"]["body"]["requested_strength"] == "subtle"
          and tags["DIRECTION_LIGHT"]["body"]["requested_strength"] == "light"
          and tags["IGNORE_CLIENT_DIRECTION_METADATA"]["synthetic_metadata"] ==
          {"user_direction": "surface_outward", "caller_supplied_only": True}, "Direction negative control changed")
    refused = tags["REJECT_DIRECTION_ARGUMENT"]
    check(refused["args"]["direction"] == "surface_outward" and refused["is_error"]
          and refused["body"]["error"] == "local_refine_invalid_direction_readback_request", "An invalid argument offered read authority")
    return {"status": "pass_no_choice", "ordinary_undecided_receipts": len(names), "user_choices": 0}


def actual_host_qa(leaf, name, owner_pid):
    path = leaf / f"{name}.json"
    call = load(path)
    tx, rx = verified(call["tx"]), verified(call["rx"])
    check(call["endpoint"]["pid"] == owner_pid and call["origin"] == "actual_unmodified_addon_TCP_queue"
          and load(tx) == call["request"] and load(rx) == call["response"], "Native control source mismatch")
    output, = (line.split("EVIDENCE_047=", 1)[1] for line in call["response"]["result"]["result"].splitlines()
               if line.startswith("EVIDENCE_047="))
    return {"receipt": pin(path), "original_value": json.loads(output)}


def protocol_proof(leaf, admission, tags):
    original = original_call(tags, "SYNTHETIC_START_NO_CHOICE", "undecided")
    control_names = ("EXEC_DEFAULT_NO_CHOICE", "OUTWARD_FIXTURE", "OBSERVE_ONLY_FIXTURE", "REVOKED_FIXTURE",
                     "OUTWARD_BEFORE_EXTERNAL_FRAME", "ACTUAL_FOREIGN_FRAME", "RESTORE_TEST_FRAME")
    native = {name: actual_host_qa(leaf, name, admission["owner_pid"]) for name in control_names}
    check(original["event"] is None and native["EXEC_DEFAULT_NO_CHOICE"]["original_value"] ==
          {"operator_return": ["CANCELLED"], "event": None}, "Scripted execute must remain an unchosen state")
    initial_event = native["OUTWARD_FIXTURE"]["original_value"]
    check(initial_event["source"] == "synthetic_host_control" and initial_event["event_type"] is None,
          "Synthetic injections must appear only as protocol controls")
    for strength in admission["trial_limits"]["strengths"]:
        reply = original_call(tags, f"REUSE_FIXTURE_{strength.upper()}", "outward")
        check(reply["event"] == initial_event and reply["binding"] == original["binding"]
              and reply["requested_strength"] == strength, "Legal strength change did not reuse the same receipt")
    for tag, reason in {"OLD_SCOPE": "scope_mismatch", "OLD_DRAFT": "draft_mismatch",
                        "OUTSIDE_ALLOWED_LEVEL": "strength_outside_registered_range"}.items():
        reply = original_call(tags, tag, "undecided")
        check(reply["event"] is None and reply["binding"] is None and reply["reason"] == reason,
              f"Invalid route recovered a usable direction at {tag}")
    check(tags["OTHER_SESSION"]["is_error"] and tags["BIND_WRONG_ACTUAL_FACE"]["is_error"]
          and original_call(tags, "ORIGINAL_STILL_VALID", "outward")["event"] == initial_event,
          "A distinct user session or real native face overwrote the original choice")
    for choice in ("observe_only", "revoked"):
        reply = original_call(tags, f"READ_{choice.upper()}", choice)
        check(reply["event"] == native[f"{choice.upper()}_FIXTURE"]["original_value"] and reply["direction"] is None,
              "A diagnosis or revocation produced a direction")
    during = original_call(tags, "READ_DURING_FOREIGN_FRAME", "invalidated")
    restored = original_call(tags, "READ_AFTER_FRAME_RESTORE", "invalidated")
    actual_foreign = native["ACTUAL_FOREIGN_FRAME"]["original_value"]
    actual_restored = native["RESTORE_TEST_FRAME"]["original_value"]
    check(actual_foreign["frame"] == admission["frame"][0] + 1 and actual_restored["frame"] == admission["frame"][0]
          and actual_foreign["at_ns"] <= during["read_at_ns"] <= actual_restored["at_ns"] <= restored["read_at_ns"]
          and during["reason"] == restored["reason"] and all(reply["event"] is None for reply in (during, restored)),
          "An expired scope exposed a direction across the actual frame change or restore")
    fresh = original_call(tags, "FRESH_SCOPE_NEEDS_CHOICE", "undecided")
    check(fresh["event"] is None and fresh["binding"]["scope_ref"] != original["binding"]["scope_ref"],
          "Fresh binding inherited an old choice")
    return {"status": "pass_protocol_only", "native_control_calls": native, "user_choices": 0}


def panel_proof(leaf, admission, tags, snaps):
    ready_path = leaf / "READY_FOR_USER.json"
    ready = load(ready_path)
    window = ready["window"]
    geometry = load(leaf / "READBACK_BOUND.json")
    ordinary = original_call(tags, "ORDINARY_READY_FOR_SELECTION", "undecided")
    initial = original_call(tags, "NO_CHOICE_BEFORE", "undecided")
    check(plain_presentation(ready, admission, ordinary, initial, geometry), "Visible panel premise differs from native or ordinary source")
    sidebar = actual_host_qa(leaf, "VISIBLE_SIDEBAR_READBACK", admission["owner_pid"])
    early = actual_host_qa(leaf, "PREPARE_VISIBLE_SIDEBAR", admission["owner_pid"])
    shown_path, enum_path = leaf / "WINDOW_SHOWN.json", leaf / "WINDOW_ENUMERATION.json"
    enumeration = load(enum_path)
    check(sidebar["original_value"] == ready["native_sidebar"] and early["original_value"] == ready["before_show_sidebar"]
          and load(shown_path) == window and enumeration["pid"] == window["pid"] and enumeration["ok"]
          and len(enumeration["main"]) == 1 and enumeration["main"][0]["hwnd"] == window["hwnd"]
          and enumeration["main"][0]["class"] == "GHOST_WindowClass"
          and str(leaf / "native/input.blend").casefold() in enumeration["main"][0]["title"].casefold(),
          "Visible sidebar was not presented in the actual owned private Blender window")
    poll = [(name, value) for name, value in tags.items() if name.startswith("READ_USER_POLL_")]
    check(bool(poll) and all(row["clock_value"]["received_ns"] >= ordinary["read_at_ns"] and not row["is_error"]
                             and row["args"]["session_id"] == admission["session"]
                             and row["args"]["scope_ref"] == ordinary["binding"]["scope_ref"] for _, row in poll),
          "No normal direction read after the visible panel was ready")
    selected = [(name, value) for name, value in poll if value["body"]["event"] is not None]
    evidence = {"presentation": pin(ready_path), "native_sidebar_source": sidebar["receipt"],
                "owned_window_shown": pin(shown_path), "owned_windows": pin(enum_path),
                "real_input_source_requires_external_user_correlation": True, "successful_readbacks": 0,
                "poll_count": len(poll), "poll_states": sorted({row["body"]["state"] for _, row in poll})}
    if not selected:
        check(not any(name.startswith("REUSE_") for name in tags), "Reuse without a native choice")
        return {**evidence, "status": "no_native_selection_received"}
    (read_tag, selected_row), = selected
    reply = selected_row["body"]
    event = reply["event"]
    first_draw = reply["ui"]["first_draw_ns"]
    check(reply["state"] == event["choice"] and reply["binding"] == ordinary["binding"]
          and reply["ui"]["version"] == ordinary["ui"]["version"] == event["version"]
          and reply["ui"]["window"] == ready["native_sidebar"]["native_window"] == event["window"]
          and event["source"] == "blender_panel_input" and len(event["id"]) == 32
          and event["event_type"] in {"LEFTMOUSE", "RET", "NUMPAD_ENTER", "SPACE"}
          and event["event_value"] in {"PRESS", "RELEASE", "CLICK"}
          and type(first_draw) is int and first_draw <= event["at_ns"]
          and window["shown_ns"] <= ordinary["read_at_ns"] <= event["at_ns"] <= ready["accept_until_ns"]
          and event["at_ns"] <= reply["read_at_ns"] <= selected_row["clock_value"]["received_ns"],
          "Unpaired or unauthorized native panel event")
    repeats = {}
    for strength in admission["trial_limits"]["strengths"]:
        tag = f"REUSE_{strength.upper()}"
        follow = original_call(tags, tag, reply["state"])
        check(follow["event"] == event and follow["binding"] == reply["binding"] and follow["requested_strength"] == strength,
              "Normal same-context read or legal strength change did not reuse the event")
        repeats[strength] = tags[tag]["rxmark"]
    check(not tags["MEASURE_STILL_AVAILABLE"]["is_error"], "No real read-only measurement after the choice")
    during = snaps.get("DURING_USER_CHOICE")
    if during:
        check(selected_row["clock_value"]["received_ns"] <= during["sample_after_ns"]
              <= tags["REUSE_SUBTLE"]["clock_value"]["start_ns"], "Independent native snapshot is outside the selected window")
    return {**evidence, "status": "native_panel_event_readback_verified_pending_human_correlation",
            "native_event": event, "first_ordinary_read": selected_row["rxmark"], "first_ordinary_read_tag": read_tag,
            "first_ordinary_latency_ns": selected_row["clock_value"]["received_ns"] - event["at_ns"],
            "legal_reuse": repeats, "successful_readbacks": 1 + len(repeats)}


def plain_presentation(ready, admission, ordinary, initial, geometry):
    window, side = ready["window"], ready["native_sidebar"]
    bound = ordinary["binding"]
    ui = ordinary["ui"]
    return (ready["title"] == "风持 V21 · 眼下主皮肤" and ready["read_only"]
            and ready["options"] == ["表面向外提拉", "只观察／方向未定", "撤回方向选择"]
            and window["pid"] == admission["owner_pid"] and "只读演示" in window["title"]
            and side["visible_sidebar"] and side["panel_registered"] and side["native_window"] == ordinary["ui"]["window"]
            and side["viewport_category"] == "Human Eye 047" and side["options"] == ["outward", "observe_only", "revoked"]
            and window["shown_ns"] <= side["at_ns"] <= ordinary["read_at_ns"]
            and ui["armed"] and type(ui["first_draw_ns"]) is int
            and ui["armed_ns"] <= ui["first_draw_ns"] <= ordinary["read_at_ns"]
            and ready["ordinary_ready"] == ordinary and initial["event"] is None and ordinary["event"] is None
            and side["scope"] == bound == initial["binding"]
            and bound["source_triangle"] == admission["triangle"] and bound["session_id"] == admission["session"]
            and bound["object"] == admission["object"] and bound["frame"][1:3] == admission["frame"]
            and bound["scope_ref"] == geometry["scope"]["scope_ref"] and bound["preview_ref"] is None
            and bound["current_geometry_sha256"] == bound["base_geometry_sha256"] and ready["accept_until_ns"] > ordinary["read_at_ns"])


def audit(leaf, out, *, candidate, panel=None):
    began = perf_counter_ns()
    admission = load(leaf / "ADMISSION.json")
    cfg = load(verified(admission["cfg"]))
    check(admission["triangle"] == 50570 and admission["trial_limits"]["strengths"] == ["subtle", "light"]
          and cfg["local_refine"].get("direction_readback", False) is candidate, "Admitted scope changed")
    check(not list((leaf / "delivery").glob("*.blend*")), "Unexpected delivery artifact")
    owner_path = leaf / "OWNER_EXIT.json"
    owner = load(owner_path)
    port = owner["released_port"]
    close_callback = owner["GUI_close_callback"]
    check(owner["status"] == "pass" and owner["pid"] == admission["owner_pid"]
          and owner["exit_code"] == 0 and owner["process_reaped"] and not owner["forced"]
          and owner["source_unchanged"] and owner["owned_copy_unchanged"] and owner["original_addon_unchanged"]
          and close_callback["pid"] == owner["pid"] == port["expected_pid"] and close_callback["stopped"]
          and not port["owned_listener"] and not port["any_listener"] and not port["rows"], "Native owner closure not proved")
    shutdown = owner["schedule_receipt"]
    check(shutdown["endpoint"]["pid"] == owner["pid"] and shutdown["endpoint"]["port"] == port["port"]
          and load(verified(shutdown["tx"])) == shutdown["request"] and load(verified(shutdown["rx"])) == shutdown["response"],
          "Native close receipt no longer matches normal owned TCP")
    failed_prefix = panel == "human" and not (leaf / "READY_FOR_USER.json").is_file()
    if failed_prefix:
        names = ["BEFORE", "BOUND"]
    elif panel:
        names = ["BEFORE", "BOUND", "USER_OR_PROTOCOL_FINAL"]
        if (leaf / "READBACK_DURING_USER_CHOICE.json").is_file():
            names.insert(-1, "DURING_USER_CHOICE")
    else:
        names = ["BEFORE", "BOUND", "DURING", "AFTER"] if candidate else ["BEFORE", "DURING", "AFTER"]
    snaps = validate_snapshots(leaf, admission, names, fresh_scope=panel == "protocol")
    receipts, tags, started, ended = assert_normal_reads(leaf, admission, candidate=candidate,
                                                        expect_archived_refusals=candidate and not panel)
    check(snaps["BEFORE"]["sample_after_ns"] <= started <= ended, "Ordinary reads did not start after native admission")
    check(ended <= close_callback["at_ns"] <= port["observed_ns"], "Native closure does not bracket final release of the owned port")
    if not failed_prefix:
        check(ended <= snaps[names[-1]]["sample_after_ns"], "Native before/after do not bracket the audited ordinary window")
    report = {"status": "actual_ordinary_read_only_invariants_pass", "admission": pin(leaf / "ADMISSION.json"),
              "native": snaps, "ordinary_connections": receipts, "raw_matched_control_packets": tags,
              "original_044_input_proof": pin(ORIGINAL_044), "owner_exit": pin(owner_path),
              "shape_key_writes": 0, "trial_attempts": 0, "renders": 0, "delivery_files": 0,
              "user_selection_status": "requires_independent_native_ui_receipt",
              "tool_window_ns": ended - started, "native_setup_ns": admission["ready_ns"] - admission["began_ns"],
              "final_close_ns": owner["elapsed_ns"], "owned_prepare_to_port_release_ns": port["observed_ns"] - admission["began_ns"],
              "audit_wall_ns": perf_counter_ns() - began}
    if failed_prefix:
        stopped = load(leaf / "RESULT.json")
        check(stopped["status"] == "fail" and not stopped["human_action_verified"]
              and original_call(tags, "NO_CHOICE_BEFORE", "undecided")["event"] is None,
              "Failed presentation unexpectedly contains an approved human action")
        sidebar = actual_host_qa(leaf, "PREPARE_VISIBLE_SIDEBAR", admission["owner_pid"])
        shown_path = leaf / "WINDOW_SHOWN.json"
        shown = pin(shown_path) if shown_path.is_file() else None
        report.update(status="closed_failed_presentation_prefix_only",
                      panel_readback={"status": ("window_shown_before_ordinary_ready" if shown else "window_not_verified_shown"),
                                      "window_shown": shown, "human_choices": 0, "sidebar_qa": sidebar,
                                      "failure": pin(leaf / "RESULT.json"), "final_native_array": "unmeasured"})
    elif panel == "protocol":
        report["panel_readback"] = protocol_proof(leaf, admission, tags)
    elif panel == "human":
        report["panel_readback"] = panel_proof(leaf, admission, tags, snaps)
    elif candidate:
        report["panel_readback"] = no_choice_proof(tags)
    with out.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("leaf", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--candidate", action="store_true")
    parser.add_argument("--panel", choices=("protocol", "human"))
    args = parser.parse_args()
    audit(args.leaf, args.output, candidate=args.candidate or bool(args.panel), panel=args.panel)
