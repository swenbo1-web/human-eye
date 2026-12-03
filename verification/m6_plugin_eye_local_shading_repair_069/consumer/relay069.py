"""Use the existing exact App execution gate with the 069 scoped tool actions."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_current_mark_readback_063"))
import relay063 as inherited

TOOL = "human_eye_local_refine"
counter = inherited.counter


def command(work, config, python):
    route = inherited.command(work, config, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def in_scope(params, allow_preview):
    if params.get("name") != TOOL:
        return inherited.old.read_only(params)
    args = params.get("arguments")
    if not isinstance(args, dict):
        return False
    op = args.get("op")
    if op == "assess_shading":
        return True
    if not allow_preview:
        return False
    if op == "preview_shading":
        return str(args.get("assessment_ref", "")).startswith("local-refine-shading-assessment:")
    if op in {"review", "view_preview", "revert"}:
        return str(args.get("preview_ref", "")).startswith("local-refine-shading-preview:")
    return False


def grant(ledger, tool, args):
    with counter.connect(ledger) as db, counter._transaction(db):
        phase, thread, _ = db.execute("SELECT * FROM phase063").fetchone()
        op = args.get("op")
        legal = ((phase == "setup" and ((tool == TOOL and in_scope({"name": tool, "arguments": args}, True))
                 or (tool == "human_eye_scene_observe" and args.get("query", {}).get("mode") == "source_region")))
                 or (phase == "post" and tool == TOOL and op == "revert"
                     and in_scope({"name":tool,"arguments":args}, True)))
        counter.require(legal and thread and not db.execute(
            "SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(), "local shading direct grant denied")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                          (phase, tool, inherited.exact_arguments(args),
                           perf_counter_ns()+90_000_000_000)).lastrowid


def entry(config):
    spec = json.loads(config.read_bytes())
    allow_preview = bool(spec.pop("formal_preview_allowed"))
    with patch.object(inherited, "formal_read", lambda params: in_scope(params, allow_preview)):
        inherited.old.ordinary.admit = inherited.request
        inherited.old.ordinary.denials = inherited.denials
        return inherited.old.ordinary.relay(spec)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    raise SystemExit(entry(parser.parse_args().config))
