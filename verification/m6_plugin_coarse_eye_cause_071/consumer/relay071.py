"""Read-only 071 App admission using the existing exact execution ledger."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_local_shading_repair_069" / "consumer"))
import relay069 as established

TOOL = established.TOOL
OP = "diagnose_coarse_eye"
inherited, counter = established.inherited, established.counter


def command(work, config, python):
    route = established.command(work, config, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def may_read(params):
    args = params.get("arguments")
    if params.get("name") == TOOL:
        return type(args) is dict and args.get("op") == OP
    return inherited.old.read_only(params)


def grant(ledger, tool, args):
    with counter.connect(ledger) as db, counter._transaction(db):
        phase, thread, _ = db.execute("SELECT * FROM phase063").fetchone()
        legal = (tool == TOOL and args.get("op") == OP
                 or tool == "human_eye_scene_observe" and args.get("query", {}).get("mode") == "source_region")
        counter.require(phase == "setup" and legal and thread and not db.execute(
            "SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(), "071 preflight read grant denied")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
            (phase, tool, inherited.exact_arguments(args), perf_counter_ns()+120_000_000_000)).lastrowid


def entry(config):
    spec = json.loads(config.read_bytes())
    if spec.pop("formal_preview_allowed", False) is not False:
        raise ValueError("071 does not allow a model preview or change")
    with patch.object(inherited, "formal_read", may_read):
        inherited.old.ordinary.admit = inherited.request
        inherited.old.ordinary.denials = inherited.denials
        return inherited.old.ordinary.relay(spec)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    raise SystemExit(entry(parser.parse_args().config))
