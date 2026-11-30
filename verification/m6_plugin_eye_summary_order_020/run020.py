"""Run the frozen 020 comparison using the qualified read-only App and Blender."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_eye_first_reply_019"))
import run019 as prior

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020")
RUNTIME = RAW / "runtime"
CYCLE = RAW.name
CONTRACT = "da0f8d9d0dbecd2f68e9a46a09dc8abdea6ae91d:docs/M6_PLUGIN_EYE_SUMMARY_ORDER_020_TASK.md"
PARENT = "0fc457269c0d2fc1667906b598997f69cbe94b71"
SERVICE = HERE / "observe/service.py"
base, setup = prior.base, prior.setup
need, now, pin, check, read, save = setup.need, setup.now, setup.pin, setup.check, setup.read, setup.save
setup.CYCLE = base.CYCLE = CYCLE
setup.RUNTIME = base.RUNTIME = RUNTIME
MODEL, EFFORT = setup.MODEL, setup.EFFORT
EYE_SERVER, EYE_TOOL = setup.EYE_SERVER, setup.EYE_TOOL
BAD = {"intent": "unregistered_purpose"}
# Keep all actual client frames. Only the qualification driver expects this one
# error and keeps exercising the same stdio session after it.
legacy_invoke = base.old.invoke


def qualification_invoke(app, opened, server, tool, args, calls):
    reply = legacy_invoke(app, opened, server, tool, args, calls)
    if server == EYE_SERVER and tool == EYE_TOOL and args == BAD and len(calls) == 1:
        need(reply["isError"] and prior.text_content(reply) ==
             {"status": "observation_unavailable", "reason": "declare_supported_eye_review_intent"},
             "Expected the actual client to receive the inherited invalid intent reply")
        return {**reply, "isError": False}
    return reply


class LifecycleProbes:
    def __init__(self, leaf, goal, mode):
        self.leaf, self.goal, self.mode = leaf, goal, mode

    def __iter__(self):
        if self.mode == "sequence":
            yield prior.observe(BAD)
            yield prior.observe({"evidence": "surface"})
        intent = {"intent": self.goal}
        yield prior.observe(intent)
        if self.mode == "sequence":
            first = prior.text_content(prior.action(self.leaf, 3)["reply"])
            photo = next(row["evidence_ref"] for row in first["sections"] if row["evidence"] == "appearance")
            yield prior.observe(intent)
            yield prior.observe({"evidence_ref": photo, "include_images": True})


def read_plan(path):
    spec = read(path)
    need(spec["cycle_id"] == CYCLE and spec["model"] == MODEL and spec["effort"] == EFFORT,
         "Frozen model route changed")
    need(spec["session_seconds"] == 540 and spec["tool_cap"] == 30,
         "Frozen request window changed")
    for ref in spec["sources"]:
        check(ref)
    need(check(spec["service"]) == SERVICE and spec["006"] == setup.production(),
         "Qualified ordinary service or installation changed")
    return spec


def qualification(path, generation):
    spec = read_plan(path)
    dst = RUNTIME / generation
    dst.mkdir(parents=True, exist_ok=False)
    start = now()
    scheduled = spec["slots"]
    need([row["id"] for row in scheduled] == [f"q{i:02}" for i in range(1, 6)],
         "Unexpected qualification slot plan")
    gui, support = setup.prepare_gui([row["asset"] for row in scheduled])
    slots, catalogs = [], {}
    base.old.invoke = qualification_invoke
    try:
        for row in scheduled:
            leaf = dst / row["id"]
            done = base.metered.attempt(leaf, row, spec, gui, support,
                                        LifecycleProbes(leaf, row["goal"], row.get("mode")))
            if done.get("opened"):
                fresh = done["opened"]["catalog"]
                known = catalogs.setdefault(row["arm"], fresh)
                need(read(check(fresh)) == read(check(known)), "Catalog drift across qualification slots")
            slots.append({"slot": row["id"], "case": row["case"], "arm": row["arm"],
                          "receipt": pin(leaf / "RESULT.json"), "status": done["status"]})
            if base.unusable(done):
                break
    finally:
        base.old.invoke = legacy_invoke
    captured = len(slots) == len(scheduled) and all(r["status"] == "pass" for r in slots)
    captured = captured and set(catalogs) == set("AB") and prior.same_catalog(catalogs)
    save(dst / "RESULT.json", {"status": "captured" if captured else "incomplete",
                              "inputs": pin(path), "catalogs": catalogs, "slots": slots,
                              "wall_ns": now() - start, "model_turns": 0})


def formal(path, gate_path, host_control_path):
    from turns020 import run
    spec = read_plan(path)
    gate = read(gate_path)
    need(gate["status"] == "pass", "Actual ordinary-client byte/pixel check is required")
    need(read(host_control_path)["status"] == "pass", "Actual historical host controls are required")
    # Both proofs are written before consuming the first scientific slot.
    qualified = read(gate_path.parent / "RESULT.json")
    need(qualified["status"] == "captured" and prior.same_catalog(qualified["catalogs"]),
         "Ordinary client preflight not captured")
    spec["catalogs"] = qualified["catalogs"]
    scheduled = spec["slots"]
    need(len(scheduled) == 28 and len({r["id"] for r in scheduled}) == 28
         and all(not r.get("followup") for r in scheduled), "Frozen denominator changed")
    dst = RUNTIME / "formal_001"
    dst.mkdir(parents=True, exist_ok=False)
    start = now()
    save(dst / "RELEASE.json", {"plan": pin(path), "wire_gate": pin(gate_path), "host_fixture": pin(host_control_path),
                               "formal_cases": len(scheduled), "at_ns": start})
    gui, support = setup.prepare_gui([row["asset"] for row in scheduled])
    base.run = run
    statuses, blocked = [], False
    for row in scheduled:
        result = {"id": row["id"], "case": row["case"], "arm": row["arm"],
                  "status": "unrun_custody", "observed_turn_submissions": 0}
        if not blocked:
            attempts = []
            for number in (1, 2):
                leaf = dst / (row["id"] if number == 1 else row["id"] + "_attempt_002")
                actual = base.metered.attempt(leaf, row, spec, gui, support)
                attempts.append(pin(leaf / "RESULT.json"))
                blocked = base.unusable(actual)
                if blocked or actual["observed_turn_submissions"] != 0 or any(leaf.glob("turn_*/SUBMISSION_INTENT.json")):
                    break
            result.update(status=actual["status"], observed_turn_submissions=actual["observed_turn_submissions"],
                          receipt=attempts[-1], attempts=attempts)
        statuses.append(result)
        save(dst / (row["id"] + "_STATUS.json"), result)
    save(dst / "RESULT.json", {"status": "held_for_custody" if blocked else "complete", "plan": pin(path),
         "release": pin(dst / "RELEASE.json"), "slots": statuses,
         "first_sessions": sum(row["observed_turn_submissions"] == 1 for row in statuses),
         "followup_turns": 0, "paid_api_calls": 0, "wall_ns": now() - start})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("qualification", "formal"))
    parser.add_argument("plan", type=Path)
    parser.add_argument("--generation", default="qualification_001")
    parser.add_argument("--wire-proof", type=Path)
    parser.add_argument("--host-proof", type=Path)
    args = parser.parse_args()
    base.old.accounting.install(base.metered, base.ctl, base.lifetimes, save)
    if args.stage == "qualification":
        qualification(args.plan, args.generation)
    else:
        need(args.wire_proof and args.host_proof, "Both checked release proofs are required")
        formal(args.plan, args.wire_proof, args.host_proof)
