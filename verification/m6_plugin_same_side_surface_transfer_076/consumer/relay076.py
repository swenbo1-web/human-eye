"""Keep the measured ordinary stdio route and the fixed per-question permissions."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import sys
from time import perf_counter_ns
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_current_mark_readback_063"))
import relay063 as inherited


TOOL = "human_eye_local_refine"
READ = {"diagnose_coarse_eye","diagnose_visible_seam","assess_eye_damage","review","measure","view_preview",
        "verify_delivery","measure_same_side_surface"}
WRITE = {"bind","preview","revert","commit"}
TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
counter = inherited.counter


def command(work,config,python):
    route=inherited.command(work,config,python)
    route["args"][4]=str(Path(__file__).resolve())
    return route


def permitted(params, operations):
    if params.get("name") != TOOL:
        return inherited.old.read_only(params)
    args=params.get("arguments")
    if not isinstance(args,dict) or args.get("op") not in operations:
        return False
    op=args["op"]
    if op=="bind":
        return args.get("goal")=="reconstruct_eye" and args.get("layer")=="shape_key"
    if op=="preview":
        return args.get("edit")=="reconstruct_eye" and str(args.get("scope_ref","")).startswith("local-refine-scope:")
    if op in {"revert","commit"}:
        if not str(args.get("preview_ref","")).startswith("local-refine-preview:"):
            return False
        if op=="commit":
            return (args.get("delivery")=="save_copy_and_reopen"
                    and str(args.get("review_ref","")).startswith("local-refine-review:")
                    and bool(TOKEN.fullmatch(str(args.get("operation_id","")))))
    return True


def operator_grant(ledger,tool,args,operations):
    with counter.connect(ledger) as db,counter._transaction(db):
        phase,thread,_=db.execute("SELECT * FROM phase063").fetchone()
        legal=permitted({"name":tool,"arguments":args},operations)
        after=(phase=="post" and tool==TOOL and args.get("op") in {"revert","verify_delivery"})
        counter.require(thread and legal and (phase=="setup" or after) and not db.execute(
            "SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(),"Unexpected experiment operator action")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                          (phase,tool,inherited.exact_arguments(args),perf_counter_ns()+120_000_000_000)).lastrowid


# The common ordinary harness uses this name for exact operator calls.
grant=operator_grant


def entry(configuration):
    spec=json.loads(configuration.read_bytes())
    operations=set(spec.pop("read_only_operations"))
    counter.require(operations and operations<=READ|WRITE,"Tool scope is not authorized for this experiment")
    with counter.connect(spec["ledger"]) as db:
        db.execute("CREATE TABLE IF NOT EXISTS claimed_076 (op TEXT PRIMARY KEY NOT NULL)")

    def pass_request(db,namespace,frame,raw):
        params=frame["params"]
        op=params.get("arguments",{}).get("op") if params.get("name")==TOOL else None
        if db.execute("SELECT phase FROM phase063").fetchone()[0]!="formal":
            return inherited.request(db,namespace,frame,raw)
        authorized=permitted(params,operations)
        if authorized and op in {"preview","commit"}:
            with counter._transaction(db):
                authorized=db.execute("INSERT OR IGNORE INTO claimed_076(op) VALUES (?)",(op,)).rowcount==1
        return counter.admit(db,namespace,frame,raw,allowed=authorized)

    with patch.object(inherited.old.ordinary,"admit",pass_request), \
         patch.object(inherited.old.ordinary,"denials",inherited.denials):
        return inherited.old.ordinary.relay(spec)


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--config",type=Path,required=True)
    raise SystemExit(entry(cli.parse_args().config))
