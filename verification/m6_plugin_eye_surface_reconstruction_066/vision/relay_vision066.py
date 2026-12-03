"""Use the ordinary transparent relay and a phase gate for genuine first-image-only answers."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / name) for name in ("m6_plugin_refine_current_mark_readback_063",
                                                        "m6_plugin_refine_readonly_model_review_054")]
import relay063 as controller
import readonly_relay054 as ordinary


TOOL = "human_eye_regional_modeling"
TOOLS = tuple(sorted((set(ordinary.TOOLS) - {"human_eye_local_refine"}) | {TOOL}))


def read_only(params):
    if params.get("name") == TOOL:
        args = params.get("arguments")
        choice = args.get("observation") if type(args) is dict else None
        return type(choice) is dict and choice.get("view") in {"front", "evidence"}
    return params.get("name") in TOOLS and ordinary.read_only(params)


def command(work, config, python):
    result = ordinary.command(work, config, python)
    result["args"][4] = str(Path(__file__).resolve())
    result["enabled_tools"] = list(TOOLS)
    result["tools"] = {name: {"approval_mode": "prompt" if name in ordinary._MUTATING_CATALOG else "approve"}
                       for name in TOOLS}
    return result


def grant(ledger, tool, arguments):
    with controller.counter.connect(ledger) as db, controller.counter._transaction(db):
        phase, thread, _ = db.execute("SELECT * FROM phase063").fetchone()
        controller.counter.require(thread and phase == "setup" and tool == TOOL and read_only({
            "name": tool, "arguments": arguments}) and
            not db.execute("SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(), "out-of-scope exact App probe")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                          (phase, tool, controller.exact_arguments(arguments), controller.perf_counter_ns()
                           + 90_000_000_000)).lastrowid


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    controller.formal_read = read_only
    ordinary.ordinary.admit = controller.request
    ordinary.ordinary.denials = controller.denials
    raise SystemExit(ordinary.ordinary.relay(json.loads(args.config.read_bytes())))
