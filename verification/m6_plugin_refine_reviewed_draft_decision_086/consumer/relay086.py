"""Use inherited App metering with the frozen prepared/discovery permissions."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_selected_point_reinspection_083" / "consumer"))
import relay083 as prior

NATIVE, M4, TOOL = prior.NATIVE, prior.COMPANION, prior.prior.m6.TOOL
counter, stock = prior.counter, prior.prior
BASE_INITIALIZE, BASE_COMMAND = prior.initialize, prior.command
DECIDE = "decide_preview"
NEW_TRIAL = {"bind", "prepare_reference_trial", "preview"}
DRAFT_ACTIONS = {"review", "commit", "revert", DECIDE}
EARLY_NOT_ALLOWED = prior.prior.m6.SECOND_QUESTION_OPERATIONS | {DECIDE}
MODES = {"prepared", "end_to_end", "wind"}


def initialize(ledger):
    BASE_INITIALIZE(ledger)
    with counter.connect(ledger) as db:
        db.execute("CREATE TABLE reviewed_draft_086 (preview TEXT PRIMARY KEY)")


def prepared_identity(ledger, reference):
    counter.require(type(reference) is str and reference.startswith("local-refine-preview:"),
                    "Actual preparation lacks its uniquely selected draft")
    with counter.connect(ledger) as db, counter._transaction(db):
        counter.require(not db.execute("SELECT 1 FROM reviewed_draft_086").fetchone(), "A prepared slot owns one actual draft")
        db.execute("INSERT INTO reviewed_draft_086 VALUES(?)", (reference,))


def command(work, configuration, python, server, cap, mode):
    route = BASE_COMMAND(work, configuration, python, server)
    route["args"][4] = str(Path(__file__).resolve())
    route["args"].extend(["--cap", str(cap), "--mode", mode])
    return route


def permitted(db, packet, operations, mode):
    args = packet.get("arguments")
    op = args.get("op") if isinstance(args, dict) and packet.get("name") == TOOL else None
    hard = stock.m6.existing.baseline.prior.earlier.permitted(packet, operations)
    if not hard:
        return False
    if mode == "prepared":
        if op in NEW_TRIAL:
            return False
        if op in DRAFT_ACTIONS:
            return db.execute("SELECT preview FROM reviewed_draft_086").fetchone() == (args.get("preview_ref"),)
        return True
    if op in EARLY_NOT_ALLOWED:
        turn = db.execute("SELECT posted_ns FROM question078 WHERE id=1").fetchone()
        return mode == "end_to_end" and turn and turn[0] is not None
    return True


def entry(config, cap, mode):
    spec = json.loads(config.read_bytes())
    expected = 6 if mode == "prepared" else 18
    counter.require(cap == expected, "Incorrect frozen ordinary scene cap")
    ledger = Path(spec["ledger"])
    with (patch.object(prior, "CAP", cap), patch.object(stock, "CAP", cap), patch.object(counter, "CAP", cap),
          patch.object(counter, "_state", prior.state)):
        if spec["server"] == M4:
            return stock.run_m4(spec)
        counter.require(spec["server"] == NATIVE, "Wrong ordinary route")
        ops = set(spec.pop("read_only_operations"))
        counter.require(ops and ops <= prior.READ | stock.m6.WRITE | {DECIDE},
                        "Unknown operation scope")

        def admit(db, namespace, frame, raw):
            if db.execute("SELECT phase FROM phase063").fetchone()[0] != "formal":
                return prior.inherited.request(db, namespace, frame, raw)
            return counter.admit(db, namespace, frame, raw, allowed=permitted(db, frame["params"], ops, mode))

        ordinary = prior.inherited.old.ordinary
        with (patch.object(ordinary, "admit", admit),
              patch.object(ordinary, "denials", lambda ident, reason: stock.m6.denial(ledger, ident, reason))):
            return ordinary.relay(spec)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--config", type=Path, required=True)
    cli.add_argument("--cap", type=int, required=True)
    cli.add_argument("--mode", choices=sorted(MODES), required=True)
    args = cli.parse_args()
    raise SystemExit(entry(args.config, args.cap, args.mode))
