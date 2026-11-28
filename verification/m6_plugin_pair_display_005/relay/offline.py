"""Audit the archived real s09/s10 bytes plus display format boundaries."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys


import importlib.util
HERE = Path(__file__).resolve().parent


def load(path):
    spec = importlib.util.spec_from_file_location("_pair_display_relay", path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


relay = load(HERE / "relay.py")
ROOT, pin, read, require, save = relay.ROOT, relay.pin, relay.read, relay.require, relay.save
HISTORY = ROOT.parent / "M6-PLUGIN-NEAREST-GUIDANCE-003/runtime/formal_001"


def one_wire(folder, direction, file):
    payload = (folder / file).read_bytes()
    capture = []
    end = 0
    rows = [json.loads(raw) for raw in (folder / "CLOCKS.jsonl").read_bytes().splitlines()]
    for row in rows:
        if row["direction"] != direction:
            continue
        require(row["offset"] == end and row["sequence"] == len(capture) + 1, "archived packet boundary is wrong")
        end += row["nbytes"]
        chunk = payload[row["offset"]:end]
        capture.append((row, chunk, json.loads(chunk)))
    require(end == len(payload), "unindexed bytes")
    return capture


def archived(slot):
    matches = []
    for folder in sorted((HISTORY / slot / "relay").glob("relay_*")):
        requests = one_wire(folder, "service_tx", "SERVICE_TX.bin")
        replies = one_wire(folder, "service_rx", "SERVICE_RX.bin")
        calls = [(row, raw, req) for row, raw, req in requests if req.get("method") == "tools/call"]
        for row, data, call in calls:
            back, = [(stamp, payload, r) for stamp, payload, r in replies if r.get("id") == call.get("id")]
            matches.append((folder, row, data, call, *back))
    match, = matches
    return match


def pair_fact(document):
    body = json.loads(document["result"]["content"][0]["text"])
    return body["facts"]["surface_proximity"], body


def compare_only_mm(before, after, mm):
    a, b = json.loads(before), json.loads(after)
    reps = 0
    if "structuredContent" in b["result"]:
        struct = b["result"]["structuredContent"]
        fact = struct["facts"]["surface_proximity"]["value"]
        require(fact.pop("distance_mm") == mm, "structured display differs")
        reps += 1
    for block in b["result"].get("content", []):
        if not isinstance(block, dict) or block.get("type") != "text":
            continue
        body = relay.tools.packet(block["text"])
        if body.get("result_kind") != "task_query":
            continue
        fact = body["facts"]["surface_proximity"]["value"]
        require(fact.pop("distance_mm") == mm, "text display differs")
        block["text"] = json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        reps += 1
    require(a == b and reps > 0, "visible response changed more than adding distance_mm")
    return reps


def historical(wire, selector, projector):
    summary = {}
    exemplar = None
    for slot in ("s09", "s10"):
        folder, tx_clock, tx, call, rx_clock, rx, reply = archived(slot)
        visible, alteration = relay.visible_bytes(rx, call, wire, selector, projector)
        expected_m, expected_mm = 0.31640625, 316.40625
        fact, body = pair_fact(reply)
        require(body["binding"]["runtime_source_sha256"] == relay.SOURCE, "old real response source differs")
        require(fact["value"]["distance_m"] == expected_m and alteration["distance_mm"] == expected_mm,
                "historical real numeric conversion")
        reps = compare_only_mm(rx, visible, expected_mm)
        inner = json.dumps({"distance_mm": expected_mm}, separators=(",", ":"))[1:-1]
        literal = json.dumps(","+inner)[1:-1].encode("ascii")
        require(visible.count(literal) == 1 and visible.replace(literal, b"", 1) == rx,
                "real archived response differs by more than insertion bytes")
        summary[slot] = {"historical_slot": pin(HISTORY/slot/"RESULT.json"),
                         "wire": {name: pin(folder/name) for name in ("SERVICE_TX.bin", "SERVICE_RX.bin", "CLOCKS.jsonl")},
                         "tx_record": tx_clock, "rx_record": rx_clock,
                         "distance_m": expected_m, "distance_mm": expected_mm, "representations": reps,
                         "only_added_bytes": len(visible)-len(rx), "real_archived_live_facts_preserved": True}
        exemplar = call, reply
    return summary, exemplar


def make_reply(example, m, *, dual=False, structured=False, status="measured"):
    original = deepcopy(example)
    fact, body = pair_fact(original)
    fact["status"] = status
    fact["value"]["distance_m"] = m
    original["result"].update(content=[{"type": "text",
        "text": json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=True)}])
    if dual or structured:
        original["result"]["structuredContent"] = deepcopy(body)
    if structured:
        original["result"]["content"] = []
    return original


def run(output):
    wire, selector, projector, installed = relay.installed_display()
    sources, (call, reply) = historical(wire, selector, projector)
    limits = sys.float_info
    overflow_expected = str(int(limits.max) * 1000)
    table = [
        ("zero", call, make_reply(reply, 0.0), 0.0),
        ("minimum_positive_float", call, make_reply(reply, float.fromhex("0x0.0000000000001p-1022")), 4.94e-321),
        ("small_submillimetre", call, make_reply(reply, 0.00025), 0.25),
        ("largest_safe_product", call, make_reply(reply, limits.max/1001), limits.max/1001*1000),
        ("overflow_string", call, make_reply(reply, limits.max), overflow_expected),
        ("exact_integer_numeric", call, make_reply(reply, 3), 3000),
        ("dual_consistent", call, make_reply(reply, 0.25, dual=True), 250.0),
        ("structured_only", call, make_reply(reply, 0.25, structured=True), 250.0),
        ("raw_measurement_unknown", call, make_reply(reply, .25, status="unknown"), None),
        ("negative_distance", call, make_reply(reply, -1.0), None),
        ("boolean_is_not_distance", call, make_reply(reply, True), None),
        ("nonfinite_inner_text", call, make_reply(reply, float("nan")), None),
        ("unmatching_pair_kind", call, make_reply(reply, .25), None),
        ("reply_error", call, deepcopy(reply), None),
        ("wrong_request_tool", deepcopy(call), deepcopy(reply), None),
        ("wrong_mode", deepcopy(call), deepcopy(reply), None),
        ("stable_id_selector", deepcopy(call), deepcopy(reply), None),
        ("same_requested_name_twice", deepcopy(call), deepcopy(reply), None),
        ("target_set_instead_of_objects", deepcopy(call), deepcopy(reply), None),
        ("visible_representations_disagree", call, make_reply(reply, .25, dual=True), None),
        ("another_rpc_id", deepcopy(call), deepcopy(reply), None),
        ("no_bound_request", None, deepcopy(reply), None),
    ]
    keyed = {label: (req, res) for label, req, res, _ in table}
    response = keyed["unmatching_pair_kind"][1]
    _, content = pair_fact(response)
    content["binding"]["objects"][0]["name"] = "WrongMesh"
    response["result"]["content"][0]["text"] = json.dumps(content, separators=(",", ":"))
    keyed["reply_error"][1]["result"]["isError"] = True
    keyed["wrong_request_tool"][0]["params"]["name"] = "human_eye_surface_nearest"
    keyed["wrong_mode"][0]["params"]["arguments"]["query"]["mode"] = "surface_nearest"
    keyed["stable_id_selector"][0]["params"]["arguments"]["query"]["objects"][0] = {"id": "blender:" + "a"*64}
    doubled = keyed["same_requested_name_twice"][0]["params"]["arguments"]["query"]["objects"]
    doubled[1] = doubled[0]
    set_style = keyed["target_set_instead_of_objects"][0]["params"]["arguments"]["query"]
    set_style["target"] = set_style.pop("objects")[0]
    keyed["visible_representations_disagree"][1]["result"]["structuredContent"]["facts"]["surface_proximity"]["value"]["distance_m"] = .125
    keyed["another_rpc_id"][0]["id"] = "different"
    outcomes = []
    for label, request, model, expected in table:
        before = wire.encode_response(model).encode("ascii")
        updated, applied = relay.visible_bytes(before, request, wire, selector, projector)
        row = {"case": label, "converted": applied is not None, "wire_bytes_delta": len(updated)-len(before)}
        if expected is None:
            require(before == updated and applied is None, "out of scope case changed: "+label)
        else:
            require(applied and type(applied["distance_mm"]) is type(expected) and applied["distance_mm"] == expected,
                    "numeric presentation mismatch: "+label)
            row["format_copies"] = compare_only_mm(before, updated, expected)
        outcomes.append(row)
    result = {"status": "pass", "historical_real_replies": sources, "controls": outcomes,
              "adapter_source": pin(HERE/"relay.py"), "offline_auditor": pin(Path(__file__)),
              "installation": installed, "new_Blender": 0, "model_turns": 0,
              "production_instances_started": 0}
    require(output.resolve().is_relative_to((ROOT/"relay").resolve()), "offline qualification outside private lane")
    output.parent.mkdir(exist_ok=True, parents=True)
    save(output, result)
    print(json.dumps(pin(output)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT/"relay/OFFLINE.json")
    args = parser.parse_args()
    run(args.out)

