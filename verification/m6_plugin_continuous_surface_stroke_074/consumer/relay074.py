"""Keep the existing measured App route and grant exact preflight operations."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"m6_plugin_expression_guided_skin_repair_073"/"consumer"))
import relay073 as prior


TOOL, inherited, counter = prior.TOOL, prior.inherited, prior.counter
READ, MUTATE = prior.READ, prior.MUTATE


def command(work, config, python):
    route = prior.command(work, config, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def grant(ledger, tool, args):
    """Permit one fully journaled operator call without affecting model permissions."""
    with counter.connect(ledger) as db, counter._transaction(db):
        phase, thread, _ = db.execute("SELECT * FROM phase063").fetchone()
        op = args.get("op")
        preflight = (phase == "setup" and (
            tool == TOOL and prior.allowed({"name":tool, "arguments":args})
            or tool == "human_eye_scene_observe" and args.get("query", {}).get("mode") == "source_region"))
        cleanup = (phase == "post" and tool == TOOL and op in {"assess_shading", "revert", "verify_delivery"}
                   and prior.allowed({"name":tool, "arguments":args}))
        counter.require(thread and (preflight or cleanup)
                        and not db.execute("SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(),
                        "074 operator action denied")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                          (phase, tool, inherited.exact_arguments(args), perf_counter_ns()+120_000_000_000)).lastrowid


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    raise SystemExit(prior.entry(parser.parse_args().config))
