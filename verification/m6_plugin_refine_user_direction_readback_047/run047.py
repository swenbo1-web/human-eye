"""Own the isolated Wind scene and ordinary read-only 047 stdio evidence."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
from time import process_time_ns
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_direction_source_045"))
import run045 as archive

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047")
ARCHIVE = archive.ROOT
CONTRACT = "0aab78f0b80d1e3d9a49bd8e2308c1aff95520a9:docs/M6_PLUGIN_REFINE_USER_DIRECTION_READBACK_047_TASK.md"
CONTRACT_BLOB = "65590a57e2dabc0973537605e2779907da8f400c"
BASELINE = archive.PRODUCT
SESSION = "local-refine-047"
PREV, prior = archive.PREV, archive.prior
BASE, REPAIR, TOOL = prior.BASE, prior.REPAIR, prior.TOOL
need, read, put, pin, checked, now = archive.need, archive.read, archive.put, archive.pin, archive.checked, archive.now
FOLDERS = {"A": "stock", "B": "candidate"}
OBSERVE = "human_eye_scene_observe"
READ_DIRECTION = "read_direction"
READ_OPS = {"measure", READ_DIRECTION}
BOUND_READ_OPS = READ_OPS | {"bind"}


def row():
    blob = prior.previous.git(["rev-parse", CONTRACT]).decode().strip()
    need(blob == CONTRACT_BLOB, "The implementation contract is not the frozen object")
    frozen = read(ARCHIVE / "intake/FROZEN.json")
    need(frozen["product"] == BASELINE and frozen["limits"]["strengths"] == ["subtle", "light"],
         "The archived ordinary Wind receipt drifted")
    public = deepcopy(frozen["assets"]["wind"])
    need(set(public) >= {"asset", "registration", "visual"}, "Original public Wind identity incomplete")
    return {key: public[key] for key in ("asset", "registration", "visual")} | {
        "id": "wind", "family": "wind", "session": SESSION, "goal": "lift_dent", "condition": "open",
        "limits": deepcopy(frozen["limits"])}


def select(arm):
    need(arm in FOLDERS, "Unknown isolated product arm")
    PREV.ROOT, PREV.SESSION, PREV.CONTRACT, PREV.FOLDERS = ROOT, SESSION, CONTRACT, FOLDERS
    return PREV.select(arm)


def export(arm, commit):
    if arm == "A":
        need(commit == BASELINE, "Wrong 047 baseline")
    select(arm).stage_source(commit)


def valid_generation(value):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", value), "Invalid private generation")
    return ROOT / "bench" / value


def snapshot(info, name):
    leaf, owner, reg = info["leaf"], info["owner"], info["registration"]
    probe = BASE.probe(owner, leaf, "NATIVE_" + name.upper(), reg["object_name"])
    native_scope = prior.stock.native_active(info, leaf, "SCOPE_" + name.upper())
    native_array = PREV.capture_native(owner, leaf, name, reg)
    result = {"probe": probe, "scope": native_scope, "arrays": pin(native_array),
              "delivery_files": [pin(p) for p in sorted((leaf / "delivery").glob("*.blend*"))],
              "sample_after_ns": now()}
    proof = leaf / ("READBACK_" + name.upper() + ".json")
    put(proof, result)
    return result


def assert_same(before, after):
    need(before["probe"] == after["probe"] and before["scope"] == after["scope"]
         and before["delivery_files"] == after["delivery_files"] == []
         and archive.native_equal(checked(before["arrays"]), checked(after["arrays"])),
         "A read-only request changed native positions, shape keys, active draft, attempts, frame or output files")


def validate_setup(info):
    reg, declared = info["registration"], info["row"]
    need(reg["source_triangle"] == 50570
         and len(reg["hard_regions"]["lower_lid"]) == 518 and len(reg["hard_regions"]["contralateral_eye"]) == 483
         and declared["limits"]["strengths"] == ["subtle", "light"],
         "The original local registration, layer protections or permitted doses changed")
    before = info["before"]
    need(before["scope"] is None and not before["delivery_files"],
         "Private Wind did not start with no active draft and no deliveries")


@contextmanager
def slot(leaf, arm, expected_commit, *, configure_local=None):
    """Yield the existing owned GUI/native connection and exact production spec."""
    began = now()
    declared = row() | {"arm": arm}
    source = select(arm).product()
    need(source["commit"] == expected_commit, "Actual runtime source differs from the frozen arm")
    reg = read(checked(declared["registration"]))
    gui = BASE.load_owner()
    gui.ASSET_SHAS = {declared["asset"]["sha256"]: "wind_047"}
    support = gui.prepare()
    owner = None
    try:
        owner = PREV.STD.boot(leaf, declared, source, support, gui)
        REPAIR.prepare_owner(owner, leaf, reg["object_name"])
        cfg = PREV.OLD.previous.OLD.config(leaf, owner, declared, source, support)
        info = {"row": declared, "owner": owner, "source": source, "leaf": leaf, "support": support,
                "source_dir": ROOT / FOLDERS[arm] / "src", "registration": reg, "session": SESSION}
        spec = read(cfg)
        local = spec["local_refine"]
        need(local["trial_limits"] == declared["limits"] and not local.get("measurement")
             and not local.get("review_file"), "Original editing premises changed")
        if configure_local is not None:
            configure_local(local, info)
        info["cfg"] = leaf / "LIVE_047.json"
        put(info["cfg"], spec)
        info["before"] = snapshot(info, "before")
        validate_setup(info)
        put(leaf / "ADMISSION.json", {"contract": CONTRACT, "source": source, "cfg": pin(info["cfg"]),
            "asset": declared["asset"], "owner_pid": owner.pid,
            "session": SESSION, "triangle": reg["source_triangle"], "object": reg["object_name"],
            "frame": reg["frame"], "trial_limits": local["trial_limits"], "baseline": info["before"],
            "phase": "ordinary_private_readonly", "ready_ns": now(), "began_ns": began})
        yield info
    finally:
        if owner is not None:
            put(leaf / "OWNER_EXIT.json", REPAIR.r1.closed_owner(owner))
        checked(declared["asset"])


class ReadOnly:
    """Reject write and image requests locally before sending any production RPC."""

    def __init__(self, rpc, leaf, name, strict_demo):
        self.rpc, self.leaf, self.name = rpc, leaf, name
        self.strict_demo = strict_demo

    def call(self, tag, tool, arguments, *, metadata=None):
        allowed = BOUND_READ_OPS if self.strict_demo else READ_OPS
        permitted = (tool == TOOL and arguments.get("op") in allowed or
                     tool == OBSERVE and arguments.get("include_image") is False and
                     (arguments.get("query") or {}).get("mode") == "source_region")
        need(permitted, "047 never forwards any native editing or image operation")
        return self._call(tag, tool, arguments, metadata=metadata)

    def reject_archived_preview(self, tag, arguments):
        """Exercise the test-only server refusal after its read-only catalog is proved."""
        need(self.strict_demo and arguments["op"] == "preview" and arguments["edit"] == "lift_dent"
             and arguments["strength"] == "subtle" and arguments["direction"] == "surface_outward"
             and arguments["session_id"] == SESSION, "Unexpected test request")
        body, error = self._call(tag, TOOL, arguments)
        need(error and "local_refine_direction_demo_read_only" in body.get("error", ""),
             "Isolated read-only mode did not stop the archived edit")
        return body

    def _call(self, tag, tool, arguments, *, metadata=None):
        result = self.rpc.rpc("tools/call", {"name": tool, "arguments": arguments,
                              **({"_meta": metadata} if metadata is not None else {})})
        parts = result["content"]
        need(len(parts) == 1 and parts[0]["type"] == "text", "Unexpected image or non-text part")
        body = json.loads(parts[0]["text"])
        clock = self.leaf / self.name / f"{self.rpc.sequence:03}_CLOCK.json"
        put(self.leaf / (tag + ".json"), {"args": arguments, "body": body, "tool": tool,
            "is_error": result["isError"], "clock": pin(clock), "synthetic_metadata": metadata})
        return body, result["isError"]


@contextmanager
def ordinary(info, name="production"):
    with REPAIR.r1.client(info["leaf"] / name, info["cfg"], info["source"]["identity"]) as rpc:
        listing = rpc.rpc("tools/list", {})["tools"]
        put(info["leaf"] / ("TOOLS_" + name.upper() + ".json"), listing)
        candidate = read(info["cfg"])["local_refine"].get("direction_readback") is True
        if candidate:
            entry, = [item for item in listing if item["name"] == TOOL]
            need(set(entry["inputSchema"]["properties"]["op"]["enum"]) == BOUND_READ_OPS,
                 "Candidate actually advertises something beyond readback, measure or bind")
        yield ReadOnly(rpc, info["leaf"], name, candidate), listing


def observe(client, info, tag):
    reg = info["registration"]
    identifier = {"name": reg["object_name"]}
    body, error = client.call(tag, OBSERVE, {"session_id": SESSION, "response_detail": "full",
        "include_image": False, "query": {"mode": "source_region", "region": {
            "object": identifier, "source_triangle_indices": [reg["source_triangle"]]},
            "reference": identifier, "requested_facts": ["surface_proximity"]}})
    ref = body.get("region_ref") or {}
    need(not error and ref.get("source_triangle_indices") == [reg["source_triangle"]]
         and ref.get("capture_generation"), "Ordinary observation did not identify the currently registered skin")
    return ref


def measure(client, ref, tag):
    body, failed = client.call(tag, TOOL, {"op": "measure", "session_id": SESSION, "region_ref": ref})
    need(not failed and body["status"] == "target_depth_unknown" and body["writes"] == 0,
         "Ordinary local measurement no longer remains independently available")
    return body


def configure_candidate(local, info):
    local["direction_readback"] = True
    local.pop("reopen", None)


def bind(client, info, region, tag="BIND_ACTUAL_REGION"):
    args = BASE.scope_request(region, info["registration"])
    args["goal"] = "lift_dent"
    body, failed = client.call(tag, TOOL, {"op": "bind", "session_id": SESSION, **args})
    need(not failed and body["status"] == "bound" and body["scope_ref"], "Could not arm the registered private skin")
    return body


def direction(client, scope, tag, *, state=None, metadata=None, **fields):
    body, failed = client.call(tag, TOOL, {"op": READ_DIRECTION, "session_id": SESSION, "scope_ref": scope, **fields},
                               metadata=metadata)
    need(not failed and body["status"] == "direction_readback" and body["read_only"] is True
         and body["writes"] == 0 and body["state"] in {"undecided", "outward", "observe_only", "revoked", "invalidated"}
         and (state is None or body["state"] == state), "Ordinary direction result differs from its frozen intent")
    need(body["direction"] == ("surface_outward" if body["state"] == "outward" else None),
         "Ordinary read projected an outward direction without an active outward choice")
    return body


def bound_invariant(info, bound):
    initial = info["before"]
    active = snapshot(info, "bound")
    scope = active["scope"]
    need(scope and scope["scope_ref"] == bound["scope_ref"] and scope["preview_ref"] is None
         and scope["ordinary_attempts"] == 0 and scope["key_sha"] is None
         and initial["probe"] == active["probe"] and not active["delivery_files"]
         and archive.native_equal(checked(initial["arrays"]), checked(active["arrays"])),
         "Arming the read-only choice changed native pose, geometry, keys, trials or file state")
    return active


def archived_entries():
    path = ARCHIVE / "RAW_044_COMPARISON_001.json"
    proof = read(path)
    need(proof["status"] == "pass" and set(proof["case_rows"]) == {"s02", "s05"},
         "045 archived raw bridge originals missing")
    cases = {name: value["arguments"] for name, value in proof["case_rows"].items()}
    need(all(args["op"] == "preview" and args["edit"] == "lift_dent"
             and args["direction"] == "surface_outward" and args["strength"] == "subtle" for args in cases.values()),
         "The common published 044 comparison arguments changed")
    return pin(path), cases


def ordinary_wire(leaf, *, intentional_preview_refusals=0):
    results = {}
    preview_count = 0
    for path in sorted(leaf.glob("*/TX.jsonl")):
        rows = [json.loads(line) for line in path.read_bytes().splitlines()]
        tools = [x["params"] for x in rows if x.get("method") == "tools/call"]
        answers = {entry["id"]: entry for line in path.with_name("RX.jsonl").read_bytes().splitlines()
                   if "id" in (entry := json.loads(line))}
        for x in rows:
            if x.get("method") != "tools/call":
                continue
            arg = x["params"]["arguments"]
            tool = x["params"]["name"]
            if tool == TOOL and arg.get("op") == "preview":
                result = answers[x["id"]]["result"]
                body = json.loads(result["content"][0]["text"])
                need(result["isError"] and "local_refine_direction_demo_read_only" in body["error"],
                     "Archived replay was not denied at the isolated read-only boundary")
                preview_count += 1
            else:
                need(tool == TOOL and arg.get("op") in BOUND_READ_OPS or
                     tool == OBSERVE and arg.get("include_image") is False,
                     "An actual ordinary operation exceeded the 047 read-only route")
        results[path.parent.name] = {"tx": pin(path), "rx": pin(path.with_name("RX.jsonl")), "calls": len(tools),
                                     "close": pin(path.with_name("CLOSED.json"))}
    need(preview_count == intentional_preview_refusals, "Actual archived replay denominator changed")
    return results


def stock_preflight(generation):
    leaf = valid_generation(generation)
    began, cpu = now(), process_time_ns()
    outcome = {"status": "fail", "models": 0, "preview_attempts": 0, "save_attempts": 0, "renders": 0}
    try:
        with slot(leaf, "A", BASELINE) as info:
            with ordinary(info) as (rpc, directory):
                editor, = [entry for entry in directory if entry["name"] == TOOL]
                need(READ_DIRECTION not in editor["inputSchema"]["properties"]["op"]["enum"],
                     "Unmodified baseline unexpectedly exposes direction readback")
                source = observe(rpc, info, "OBSERVE_ORDINARY")
                value = measure(rpc, source, "MEASURE_ORDINARY")
                during = snapshot(info, "during")
                assert_same(info["before"], during)
            end = snapshot(info, "after")
            assert_same(info["before"], end)
            outcome.update(status="pass_stock_readonly", source=info["source"], target_depth=value["status"],
                           start=info["before"], during=during, end=end, wire=ordinary_wire(leaf))
    except Exception:
        outcome["error"] = traceback.format_exc()
        print(outcome["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        outcome.update(wall_ns=now() - began, controller_cpu_ns=process_time_ns() - cpu)
        if (leaf / "OWNER_EXIT.json").is_file():
            outcome["owner_exit"] = pin(leaf / "OWNER_EXIT.json")
        put(leaf / "RESULT.json", outcome)
    return outcome["status"] == "pass_stock_readonly"


def archived_preview_refs(client, scope):
    proof, cases = archived_entries()
    replays = {}
    for name, original in cases.items():
        # This read-only mode cannot mint a current edit plan. Retain the
        # actual old plan reference in the old request and verify that the
        # server denies the entire editing operation before considering it.
        request = {**original, "session_id": SESSION, "scope_ref": scope}
        body = client.reject_archived_preview("DENY_044_" + name.upper(), request)
        replays[name] = {"adapted_session_and_scope_only": request,
                         "original_plan_unavailable_in_read_only_mode": True,
                         "denied_before_native_write": True, "error": body["error"]}
    return {"original_045_receipt": proof, "cases": replays}


def candidate_preflight(generation, commit):
    leaf = valid_generation(generation)
    began, cpu = now(), process_time_ns()
    outcome = {"status": "fail", "models": 0, "actual_trial_attempts": 0, "save_attempts": 0, "renders": 0,
               "real_user_choices": 0}
    try:
        with slot(leaf, "B", commit, configure_local=configure_candidate) as info:
            with ordinary(info) as (rpc, directory):
                source = observe(rpc, info, "OBSERVE_ORDINARY")
                value = measure(rpc, source, "MEASURE_ORDINARY")
                bound = bind(rpc, info, source)
                reference = bound["scope_ref"]
                armed = bound_invariant(info, bound)
                pending = direction(rpc, reference, "DIRECTION_UNDECIDED", state="undecided")
                need(pending["event"] is None and pending["allowed_strengths"] == ["subtle", "light"],
                     "An undisclosed choice or different strengths were present before the user")
                legal = {}
                for strength in ("subtle", "light"):
                    accepted = direction(rpc, reference, "DIRECTION_" + strength.upper(),
                                         state="undecided", strength=strength)
                    need(accepted["event"] is None and accepted["binding"] == pending["binding"],
                         "A legal strength change was treated as direction or changed the binding")
                    legal[strength] = accepted
                fabricated = {"user_direction": "surface_outward", "caller_supplied_only": True}
                metadata = direction(rpc, reference, "IGNORE_CLIENT_DIRECTION_METADATA",
                                     state="undecided", strength="subtle", metadata=fabricated)
                need(metadata["event"] is None and metadata["binding"] == pending["binding"],
                     "Caller metadata acquired authority to set direction")
                args = {"op": READ_DIRECTION, "session_id": SESSION, "scope_ref": reference}
                extra, rejected = rpc.call("REJECT_DIRECTION_ARGUMENT", TOOL, {**args, "direction": "surface_outward"})
                need(rejected and extra["status"] == "error", "A caller-provided direction entered the read path")
                replay = archived_preview_refs(rpc, reference)
                still = direction(rpc, reference, "DIRECTION_AFTER_044_REPLAYS", state="undecided")
                need(still["event"] is None and still["binding"] == pending["binding"],
                     "Retained preview calls created a direction source")
                during = snapshot(info, "during")
                assert_same(armed, during)
            end = snapshot(info, "after")
            assert_same(armed, end)
            outcome.update(status="pass_candidate_no_choice", source=info["source"], user_evidence=None,
                           start=info["before"], bound=armed, during=during, end=end, readout=pending,
                           ordinary_measure=value["status"], same_scope_legal_strengths=list(legal),
                           archived_044_control=replay, wire=ordinary_wire(leaf, intentional_preview_refusals=2))
    except Exception:
        outcome["error"] = traceback.format_exc()
        print(outcome["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        outcome.update(wall_ns=now() - began, controller_cpu_ns=process_time_ns() - cpu)
        if (leaf / "OWNER_EXIT.json").is_file():
            outcome["owner_exit"] = pin(leaf / "OWNER_EXIT.json")
        put(leaf / "RESULT.json", outcome)
    return outcome["status"] == "pass_candidate_no_choice"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("export", "stock-preflight", "candidate-preflight"))
    parser.add_argument("--generation")
    parser.add_argument("--arm", choices=tuple(FOLDERS))
    parser.add_argument("--commit")
    args = parser.parse_args()
    if args.stage == "export":
        need(args.arm and args.commit, "An isolated arm and exact source commit are required")
        export(args.arm, args.commit)
    elif args.stage == "stock-preflight":
        need(args.generation, "A new private generation is required")
        raise SystemExit(0 if stock_preflight(args.generation) else 1)
    else:
        need(args.generation and args.commit, "A new generation and the fixed candidate are required")
        raise SystemExit(0 if candidate_preflight(args.generation, args.commit) else 1)
