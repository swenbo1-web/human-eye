"""Bind the four frozen 013 tool failures to the real tool, app and Blender archives."""
from __future__ import annotations

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from time import perf_counter_ns

PREVIOUS = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013")
OLD_FORMAL = PREVIOUS / "runtime/formal_recovery_001"
OUT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-RECHECK-014/engineering/audit/originals_001/RESULT.json")
CASES = (
    ("s02", "v223e6b", 2, 3, "contour-822b60b7f21b2dfa8a1e3c06", "DELIVERY"),
    ("s03", "v4a5f15", 3, 6, None, "COMMITTED"),
    ("s06", "vec886d", 1, 2, "contour-ab35eace33c0a7d40e2dec37", "DELIVERY"),
    ("s07", "vf05072", 1, 4, None, "COMMITTED"),
)


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": path.as_posix(), "bytes": path.stat().st_size, "sha256": digest}


def checked(receipt):
    resolved = pin(receipt["path"])
    assert all(receipt[key] == resolved[key] for key in ("bytes", "sha256"))
    return Path(resolved["path"])


def write_new(path, result):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def select(rows, predicate):
    row, = [row for row in rows if predicate(row)]
    return row


def body(result):
    text, = (part["text"] for part in result["content"] if part["type"] == "text")
    return json.loads(text)


def instance(server):
    lease_path = server / "BUSINESS_OWNER.json"
    lease = read(lease_path)
    owner = (server / lease["relative_instance"]).resolve(strict=True)
    assert owner.parent == (server / "instances").resolve(strict=True)
    assert str(lease["pid"]) == owner.name and read(owner / "INSTANCE.json")["pid"] == lease["pid"]
    occupied = {path.parent.parent for path in owner.parent.glob("*/business/[0-9][0-9][0-9]") if path.is_dir()}
    assert occupied == {owner}
    return owner


def frame(path, offset, size):
    with path.open("rb") as stream:
        stream.seek(offset)
        data = stream.read(size)
    assert len(data) == size > 0
    return json.loads(data), {"offset": offset, "bytes": size, "sha256": sha256(data).hexdigest()}


def wire(owner, request):
    journal = owner / "WIRE.jsonl"
    tx, rx = (owner / name for name in ("MCP_IN.bin", "MCP_OUT.bin"))
    row = select((json.loads(line) for line in journal.read_bytes().splitlines()),
                 lambda item: item["method"] == "tools/call" and item["id"] == request["id"])
    actual, request_frame = frame(tx, row["input_offset"], row["input_bytes"])
    reply, reply_frame = frame(rx, row["output_offset"], row["output_bytes"])
    assert actual == request and reply["id"] == request["id"] and "result" in reply
    return reply["result"], {"journal": pin(journal), "input": pin(tx), "reply": pin(rx),
                             "input_frame": request_frame, "reply_frame": reply_frame,
                             "native_received_ns": row["received_ns"], "native_reply_ns": row["before_reply_ns"]}


def app(attempt, order, request, result, native):
    turn_path = attempt / "turn_1/TURN.json"
    turn = read(turn_path)
    called = turn["tools"][order - 1]
    item = called["item"]
    assert item["tool"] == request["params"]["name"]
    assert item["arguments"] == request["params"]["arguments"] and item["status"] == "failed"
    assert item["result"]["content"] == result["content"]
    assert request["params"]["_meta"]["callId"] == item["id"]
    assert native["native_received_ns"] <= native["native_reply_ns"] <= called["closed_ns"]
    raw, clock = (attempt / "app_protocol" / name for name in ("RX.jsonl", "RX_TIMES.jsonl"))
    with raw.open("rb") as stream:
        matched = []
        for line in clock.read_bytes().splitlines():
            stamp = json.loads(line)
            assert stream.tell() == stamp["offset"]
            data = stream.read(stamp["bytes"])
            event = json.loads(data)
            params = event.get("params", {})
            if event.get("method") == "item/completed" and params.get("item", {}).get("id") == item["id"]:
                assert params["turnId"] == turn["turn_id"] and params["item"] == item
                matched.append({**stamp, "sha256": sha256(data).hexdigest()})
        assert stream.read(1) == b""
    event, = matched
    assert event["at_ns"] == called["closed_ns"]
    return {"turn": pin(turn_path), "events": pin(raw), "clock": pin(clock), "completion_frame": event,
            "item_id": item["id"], "app_tool_started_ns": called["begin_ns"], "call_status": item["status"],
            "was_exact_result_content": True,
            "broker_receive_minus_app_started_ns": native["native_received_ns"] - called["begin_ns"]}


def original(case, expected_reference):
    slot, fixture, first, failed, old_ref, terminal = case
    attempt = OLD_FORMAL / slot / "attempt_001"
    result_path = attempt / "RESULT.json"
    attempt_result = read(result_path)
    assert attempt_result["fixture_id"] == fixture and attempt_result["arm"] == "B"
    assert attempt_result["observed_turn_submissions"] == 1
    assert checked(attempt_result["reference"]) == expected_reference
    checked(attempt_result["owned_input"])
    server = attempt / "server"
    owner = instance(server)
    target = owner / "business" / f"{failed:03}"
    request_path, reply_path = (target / f"MCP_{key}.json" for key in ("REQUEST", "REPLY_META"))
    request, meta = read(request_path), read(reply_path)
    result, native = wire(owner, request)
    target_reason = ("a_local_window_is_required_for_focus_images" if old_ref
                     else "contour_reference_requires_same_unedited_scene")
    args = {"evidence_ref": old_ref, "include_images": True} if old_ref else {}
    assert request["params"]["name"] == meta["name"] == "find_reference_contour"
    assert request["params"]["arguments"] == args and request["id"] == meta["request_id"]
    assert result["isError"] and meta["is_error"] and not meta["images"]
    assert meta["result"] == body(result) == {"status": "error", "reason": target_reason}
    first_dir = owner / "business" / f"{first:03}"
    observation_path = first_dir / "contour/BLENDER_RESULT.json"
    first_meta = read(first_dir / "MCP_REPLY_META.json")
    assert not first_meta["is_error"] and first_meta["name"] == "find_reference_contour"
    first_body = first_meta["result"]
    if old_ref:
        assert first_body["evidence_ref"] == old_ref and first_body["status"] == "no_change"
    else:
        assert first_body["status"] == "local_deviation"
        last_apply = read(target.parent / f"{failed-1:03}/MCP_REPLY_META.json")
        assert last_apply["name"] == "blender_apply" and not last_apply["is_error"]
        assert last_apply["result"]["status"] == "saved_and_independently_reopened"
    end_path = owner / f"{terminal}.json"
    material = read(end_path)["readback"]
    assert material["action"] == "reopen" and material["status"] == "independently_reopened" and material["background"]
    reopen = {key: pin(checked(material[key])) for key in ("input", "geometry", "source_metadata", "front")}
    current_base = PREVIOUS / "engineering/holdout/attempt_001" / fixture / "current_readback"
    starting_pin = {name: pin(current_base / name) for name in ("NATIVE.npz", "NATIVE.json", "FRONT.png", "NATIVE_RESULT.json", "PROCESS.json")}
    return {"slot": slot, "fixture": fixture, "attempt": pin(result_path),
            "stage": "normal_local_images" if old_ref else "post_apply_empty_query",
            "arguments": args, "rpc_id": request["id"], "prior_behavior": meta["result"],
            "opaque_reference_rule": "use the new session's corresponding minted reference" if old_ref else None,
            "broker_owner": pin(server / "BUSINESS_OWNER.json"),
            "broker_request": pin(request_path), "broker_reply_metadata": pin(reply_path),
            "wire": native, "actual_app": app(attempt, failed, request, result, native),
            "initial_observation": pin(observation_path), "initial_contour_reply": pin(first_dir / "MCP_REPLY_META.json"),
            "initial_images": {role: pin(owner / "images" / f"{role}.png") for role in ("reference", "current")},
            "independently_reopened_initial_fixture": starting_pin,
            "independently_reopened_result": {"receipt": pin(end_path), **reopen, "geometry_digest": material["exact_digest"]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    started = perf_counter_ns()
    frozen_prior = PREVIOUS / "freeze/PUBLIC.json"
    expected_reference = checked(read(frozen_prior)["reference"])
    rows = [original(case, expected_reference) for case in CASES]
    write_new(args.output, {"status": "pass", "cases_validated": len(rows), "historical": True,
                           "prior_public": pin(frozen_prior), "prior_seal": pin(OLD_FORMAL / "RESULT.json"),
                           "source": pin(__file__), "cases": rows, "wall_ns": perf_counter_ns()-started})
    print(json.dumps(pin(args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
