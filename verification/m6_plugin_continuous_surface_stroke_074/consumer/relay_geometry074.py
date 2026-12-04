"""Enforce exact setup calls and one user-authorized geometry preview and save."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import relay074 as shade


TOOL, inherited, counter = shade.TOOL, shade.inherited, shade.counter
SESSION = "continuous-surface-074"
OPERATIONS = {"diagnose_coarse_eye","diagnose_visible_seam","assess_eye_damage","bind","preview",
              "view_preview","review","revert","commit","verify_delivery"}


def command(work, config, python):
    route = shade.command(work,config,python)
    route["args"][4]=str(Path(__file__).resolve())
    return route


def allowed(params):
    if params["name"] != TOOL:
        return inherited.old.read_only(params)
    args = params.get("arguments")
    if not isinstance(args,dict) or args.get("session_id",SESSION)!=SESSION:
        return False
    op = args.get("op")
    if op=="bind":
        return args.get("goal")=="reconstruct_eye" and args.get("layer")=="shape_key"
    if op=="preview":
        return (args.get("edit")=="reconstruct_eye" and args.get("strength")=="moderate"
                and str(args.get("scope_ref","")).startswith("local-refine-scope:"))
    if op in {"view_preview","review","revert","commit"}:
        if not str(args.get("preview_ref","")).startswith("local-refine-preview:"):
            return False
        if op=="commit":
            return (args.get("delivery")=="save_copy_and_reopen"
                    and str(args.get("review_ref","")).startswith("local-refine-review:")
                    and bool(shade.prior.TOKEN.fullmatch(str(args.get("operation_id","")))))
        return True
    return op in {"diagnose_coarse_eye","diagnose_visible_seam","assess_eye_damage","verify_delivery"}


def grant(ledger, tool, args):
    with counter.connect(ledger) as db, counter._transaction(db):
        phase, thread, _ = db.execute("SELECT * FROM phase063").fetchone()
        op = args.get("op")
        setup = (phase=="setup" and (tool==TOOL and allowed({"name":tool, "arguments":args})
                 or tool=="human_eye_scene_observe" and args.get("query",{}).get("mode")=="source_region"))
        cleanup = phase=="post" and tool==TOOL and op in {"revert","verify_delivery"} and allowed({"name":tool,"arguments":args})
        counter.require(thread and (setup or cleanup) and not db.execute("SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(),
                        "074 geometry operator task out of phase")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                          (phase,tool,inherited.exact_arguments(args),perf_counter_ns()+120_000_000_000)).lastrowid


def entry(config):
    settings=json.loads(config.read_bytes())
    may_edit=settings.pop("formal_preview_allowed") is True
    with counter.connect(settings["ledger"]) as db:
        db.execute("CREATE TABLE IF NOT EXISTS claimed_074_geometry (op TEXT PRIMARY KEY NOT NULL)")

    def scoped(db, namespace, frame, raw):
        params=frame["params"]
        op=params.get("arguments",{}).get("op") if params["name"]==TOOL else None
        if db.execute("SELECT phase FROM phase063").fetchone()[0] != "formal":
            return inherited.request(db,namespace,frame,raw)
        admitted=allowed(params) and (may_edit or op not in {"bind","preview","revert","commit"})
        if admitted and op in {"preview","commit"}:
            with counter._transaction(db):
                admitted=db.execute("INSERT OR IGNORE INTO claimed_074_geometry(op) VALUES (?)",(op,)).rowcount==1
        return counter.admit(db,namespace,frame,raw,allowed=admitted)

    with patch.object(inherited.old.ordinary,"admit",scoped), patch.object(inherited.old.ordinary,"denials",inherited.denials):
        return inherited.old.ordinary.relay(settings)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,required=True)
    raise SystemExit(entry(parser.parse_args().config))
