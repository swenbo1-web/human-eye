"""Retain the ordinary service wire and meter only permitted read operations."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_current_mark_readback_063"))
import relay063 as inherited


TOOL = "human_eye_local_refine"
counter = inherited.counter
READ_ONLY = {"review", "measure", "view_preview", "assess_surface_target"}


def command(work, config, python):
    result = inherited.command(work,config,python)
    result["args"][4] = str(Path(__file__).resolve())
    return result


def permitted(params, operations):
    if params.get("name") != TOOL:
        return inherited.old.read_only(params)
    args = params.get("arguments")
    return isinstance(args,dict) and args.get("op") in operations


def grant(ledger,tool,args,operations):
    with counter.connect(ledger) as db,counter._transaction(db):
        phase,thread,_ = db.execute("SELECT * FROM phase063").fetchone()
        legal = permitted({"name":tool,"arguments":args},operations)
        counter.require(phase=="setup" and thread and legal and not db.execute(
            "SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(),"Unexpected read-only operator action")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                          (phase,tool,inherited.exact_arguments(args),perf_counter_ns()+120_000_000_000)).lastrowid


def entry(configuration):
    spec = json.loads(configuration.read_bytes())
    spec.pop("formal_preview_allowed",False)
    operations = set(spec.pop("read_only_operations"))
    counter.require(operations and operations <= READ_ONLY,"Scope includes an operation not approved for read-only use")
    with patch.object(inherited,"formal_read",lambda params: permitted(params,operations)), \
         patch.object(inherited.old.ordinary,"admit",inherited.request), \
         patch.object(inherited.old.ordinary,"denials",inherited.denials):
        return inherited.old.ordinary.relay(spec)


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--config",type=Path,required=True)
    raise SystemExit(entry(cli.parse_args().config))
