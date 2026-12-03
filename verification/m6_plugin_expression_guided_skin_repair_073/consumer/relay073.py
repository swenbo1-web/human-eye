"""Keep App custody and admit only the current registered shading operation."""
import argparse
import json
from pathlib import Path
import re
import sys
from time import perf_counter_ns
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_eye_local_shading_repair_069"/"consumer"))
import relay069 as established


TOOL, inherited, counter = established.TOOL,established.inherited,established.counter
READ = {"assess_shading","diagnose_visible_seam","view_preview","review","verify_delivery"}
MUTATE = {"preview_shading","revert","commit"}
TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")


def command(work, config, python):
    route = established.command(work,config,python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def allowed(params):
    args = params.get("arguments")
    if params.get("name") != TOOL:
        return inherited.old.read_only(params)
    if not isinstance(args,dict):
        return False
    op = args.get("op")
    ref = str(args.get("preview_ref",""))
    operation = str(args.get("operation_id",""))
    if op in {"diagnose_visible_seam","assess_shading"}:
        return True
    if op == "preview_shading":
        return (str(args.get("assessment_ref","")).startswith("local-refine-shading-assessment:")
                and bool(TOKEN.fullmatch(str(args.get("reference_id",""))))
                and args.get("amount","full") in {"half","full"})
    if op in {"view_preview","review","revert"}:
        return ref.startswith("local-refine-shading-preview:")
    if op == "commit":
        return (ref.startswith("local-refine-shading-preview:")
                and str(args.get("review_ref","")).startswith("local-refine-shading-review:")
                and bool(TOKEN.fullmatch(operation)) and args.get("delivery")=="save_copy_and_reopen")
    return op == "verify_delivery" and bool(TOKEN.fullmatch(operation))


def grant(ledger,tool,args):
    with counter.connect(ledger) as db,counter._transaction(db):
        phase,thread,_ = db.execute("SELECT * FROM phase063").fetchone()
        op = args.get("op")
        legal = (phase=="setup" and (tool==TOOL and op in {"diagnose_visible_seam","assess_shading"}
                    or tool=="human_eye_scene_observe" and args.get("query",{}).get("mode")=="source_region")
                 or phase=="post" and tool==TOOL and op in {"assess_shading","revert","verify_delivery"})
        counter.require(thread and legal and not db.execute("SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(),
                        "073 operator action out of phase")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                          (phase,tool,inherited.exact_arguments(args),perf_counter_ns()+120_000_000_000)).lastrowid


def entry(config):
    spec = json.loads(config.read_bytes())
    formal_preview = spec.pop("formal_preview_allowed") is True
    with counter.connect(spec["ledger"]) as db:
        db.execute("CREATE TABLE IF NOT EXISTS claimed_073 (op TEXT PRIMARY KEY NOT NULL)")

    def scoped(db,namespace,frame,raw):
        params = frame["params"]
        operation = params.get("arguments",{}).get("op") if params.get("name")==TOOL else None
        if db.execute("SELECT phase FROM phase063").fetchone()[0] != "formal":
            return inherited.request(db,namespace,frame,raw)
        admitted = allowed(params) and (formal_preview or operation not in MUTATE)
        if admitted and operation in {"preview_shading","commit"}:
            # Denied or interrupted first attempts are recorded and never replaced.
            with counter._transaction(db):
                admitted = db.execute("INSERT OR IGNORE INTO claimed_073(op) VALUES (?)",(operation,)).rowcount==1
        return counter.admit(db,namespace,frame,raw,allowed=admitted)

    with patch.object(inherited.old.ordinary,"admit",scoped), patch.object(inherited.old.ordinary,"denials",inherited.denials):
        return inherited.old.ordinary.relay(spec)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",required=True,type=Path)
    raise SystemExit(entry(parser.parse_args().config))
