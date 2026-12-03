"""Read the ordinary 044 production path with no model, trial, or image calls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_explicit_strength_044"))
import run044 as prior

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-DIRECTION-SOURCE-045")
OLD = prior.ROOT
PARENT = "16bb26452398d544638187ee1ab524d43d74af03"
PRODUCT = "cd05c01ebf05628861e4f1c78097bf121c51d232"
CONTRACT = "7bc8e1bd137d869c79c5b3023165e5593b1339d3:docs/M6_PLUGIN_REFINE_DIRECTION_SOURCE_045_TASK.md"
BLOB = "4e44d7f326d6eb31045a19d4639fdba2200174d1"
FROZEN = ROOT / "intake/FROZEN.json"
SESSION = "local-refine-045"
PREV = prior.PREV
need, read, put, pin, checked, now = prior.need, prior.read, prior.put, prior.pin, prior.checked, prior.now


def prepare():
    blob = prior.previous.git(["rev-parse", CONTRACT]).decode().strip()
    need(blob == BLOB, "Wrong frozen contract")
    original = read(prior.FROZEN)
    need(original["products"]["B"] == PRODUCT, "Old loaded candidate mismatch")
    FROZEN.parent.mkdir(parents=True, exist_ok=False)
    put(FROZEN, {**original, "cycle": ROOT.name, "contract": CONTRACT, "contract_blob": BLOB,
                 "parent": PARENT, "product": PRODUCT, "models": 0, "trials": 0, "render_calls": 0,
                 "fixed_044_intake": pin(prior.FROZEN), "fixed_044_inventory": pin(OLD / "RAW_INVENTORY.json"),
                 "formal_control": pin(OLD / "runtime/INDEPENDENT_FORMAL_NATIVE_FINAL.json"),
                 "synthetic_read_controls": ["extra_operation_arguments", "opaque_request_metadata"]})
    initialize()
    PREV.export("B", PRODUCT)


def initialize():
    prior.ROOT, prior.FROZEN, prior.CONTRACT, prior.SESSION = ROOT, FROZEN, CONTRACT, SESSION
    prior.initialize()


def call(rpc, leaf, tag, name, args, **kwargs):
    result = rpc.rpc("tools/call", {"name": name, "arguments": args, **kwargs})
    chunks = result["content"]
    need(len(chunks) == 1 and chunks[0]["type"] == "text", "Read-only probe unexpectedly emitted images")
    body = json.loads(chunks[0]["text"])
    clock = pin(leaf / "production" / f"{rpc.sequence:03}_CLOCK.json")
    put(leaf / (tag + ".json"), {"args": args, "is_error": result["isError"], "body": body, "clock": clock,
                                "test_supplied_metadata": kwargs or None})
    return body, result["isError"]


def payload_state(body):
    return {k: body.get(k) for k in ("status", "region_id", "target_depth_mm", "writes")}


def native_equal(before_path, after_path):
    with np.load(before_path, allow_pickle=False) as before, np.load(after_path, allow_pickle=False) as after:
        return set(before.files) == set(after.files) and all(
            np.array_equal(before[key], after[key]) for key in before.files)


def probe(name):
    initialize()
    leaf = ROOT / "bench" / name
    began = now()
    record = {"status": "fail", "models": 0, "preview_attempts": 0, "writes": 0, "images": 0}
    try:
        with prior.slot("s02", leaf) as info:
            arm = info["source"]
            need(arm["commit"] == PRODUCT, "Actual product differs")
            cfg = read(info["cfg"])["local_refine"]
            region_id = info["registration"]["source_triangle"]
            before = prior.stock.native_active(info, leaf, "NATIVE_SCOPE_BEFORE")
            need(before is None and not prior.stock.disk_files(leaf), "Probe did not start without an active draft")
            with prior.REPAIR.r1.client(leaf / "production", info["cfg"], arm["identity"]) as rpc:
                tools = rpc.rpc("tools/list", {})["tools"]
                put(leaf / "TOOLS.json", tools)
                editor, = [tool for tool in tools if tool["name"] == prior.TOOL]
                schema = editor["inputSchema"]
                need("direction" in schema["properties"] and "user_direction" not in schema["properties"],
                     "Unexpected user-direction authority interface in this tool catalog")
                source, _ = PREV.observed(rpc, leaf, info["registration"], tag="LIVE_REGISTERED_FACE", image=False)
                ref = source["region_ref"]
                need(ref["source_triangle_indices"] == [region_id] and ref["capture_generation"],
                     "Source face was not confirmed at the active native scene")
                args = {"op": "measure", "session_id": SESSION, "region_ref": ref}
                base, err = call(rpc, leaf, "MEASURE_WITHOUT_DIRECTION", prior.TOOL, args)
                need(not err and base["status"] == "target_depth_unknown" and base["writes"] == 0,
                     "Configured read-only measure did not resolve ordinary facts")
                fake = {"user_direction": "surface_outward", "client_authored_test_marker": "synthetic_not_user_consent"}
                metadata, err = call(rpc, leaf, "IGNORE_CLIENT_METADATA", prior.TOOL, args, _meta=fake)
                need(not err and payload_state(base) == payload_state(metadata),
                     "Caller metadata changed a native read-only result")
                bad, err = call(rpc, leaf, "REJECT_AUTHORITY_ARGUMENT", prior.TOOL,
                                {**args, "user_direction": "surface_outward"})
                need(err and bad["status"] == "error", "New authorizing argument reached an ordinary operation")
            after = prior.stock.native_active(info, leaf, "NATIVE_SCOPE_AFTER")
            same = prior.stock.current(info, leaf, "NATIVE_SIGNAL_AFTER_READ") == info["before"]
            arrays = PREV.capture_native(info["owner"], leaf, "after_read", info["registration"])
            need(before is None and after is None and same and native_equal(leaf / "NATIVE_BEFORE.npz", arrays) and
                 not prior.stock.disk_files(leaf), "Read-only test altered owned source, active shape or delivery")
            requests = [json.loads(line) for line in (leaf / "production/TX.jsonl").read_bytes().splitlines()]
            calls = [q["params"]["arguments"] for q in requests if q.get("method") == "tools/call"]
            need(len(calls) == 4 and all(c.get("include_image") is False or c.get("op") == "measure" for c in calls),
                 "Unexpected operation in actual production wire")
            record.update(status="pass_readonly_boundary", booted_source=arm, ordinary_session=SESSION,
                          native_triangle=region_id, native_scope_before=before, native_scope_after=after,
                          before=pin(leaf / "NATIVE_BEFORE.npz"), after=pin(arrays), shape_and_pose_exact=True,
                          ordinary_calls=len(calls), measure=payload_state(base),
                          client_metadata_is_synthetic=True, metadata_did_not_change_read=True,
                          unknown_authority_argument_rejected=bad["error"], first_user_evidence=None,
                          direction_authority_in_read_path="not_observed",
                          config_capabilities=sorted(cfg),
                          tools_catalog=pin(leaf / "TOOLS.json"),
                          ordinary_tx=pin(leaf / "production/TX.jsonl"),
                          ordinary_rx=pin(leaf / "production/RX.jsonl"))
    except Exception:
        record["traceback"] = traceback.format_exc()
        print(record["traceback"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        record["complete_wall_ns"] = now() - began
        if (leaf / "OWNER_EXIT.json").is_file():
            record["owner_exit"] = pin(leaf / "OWNER_EXIT.json")
        put(leaf / "RESULT.json", record)
    print(record["status"], flush=True)
    return record["status"] == "pass_readonly_boundary"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    sub.add_parser("probe").add_argument("generation")
    args = cli.parse_args()
    if args.command == "prepare":
        prepare()
    else:
        raise SystemExit(0 if probe(args.generation) else 1)
