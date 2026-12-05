"""Join both ordinary providers in one actual App execution ledger."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_prepare_selected_reference_081" / "consumer"))
import relay081 as m6

CAP, counter, inherited = m6.CAP, m6.counter, m6.inherited
NATIVE, COMPANION = "human_eye", "m4"
M4_TOOL = "human_eye_scene_observe"
M4_MODES = {"native_appearance", "registered_frame_pick", "source_region"}
STATE = counter._state
ORIGINAL_OBSERVE = counter.observe
prepare_questions, allow_second_question = m6.prepare_questions, m6.allow_second_question


def initialize(ledger):
    inherited.init(ledger)
    with counter.connect(ledger) as db:
        db.executescript("""
            CREATE TABLE execution_namespace_082 (execution_id TEXT PRIMARY KEY, server TEXT NOT NULL);
        """)


def app_observe(ledger, stamp, frame, servers):
    server = ((frame.get("params") or {}).get("item") or {}).get("server")
    if server not in servers:
        return
    with patch.object(counter, "SERVER", server):
        hit = counter.app_execution(frame)
        if hit:
            identity = hit[0]
            with counter.connect(ledger) as db, counter._transaction(db):
                db.execute("INSERT OR IGNORE INTO execution_namespace_082 VALUES (?,?)", (identity, server))
                now, = db.execute("SELECT server FROM execution_namespace_082 WHERE execution_id=?", (identity,)).fetchone()
                counter.require(now == server, "App execution id changed MCP server")
        ORIGINAL_OBSERVE(ledger, stamp, frame)


def provider_state(db, route):
    state, deadline, existing = STATE(db, route)
    if existing is not None:
        owner = db.execute("SELECT server FROM execution_namespace_082 WHERE execution_id=?", (route[0],)).fetchone()
        if owner != (counter.SERVER,):
            return "unbound_execution", deadline, None
    return state, deadline, existing


def command(work, spec, python, server):
    route = m6.command(work, spec, python)
    route["args"][4] = str(Path(__file__).resolve())
    if server == COMPANION:
        route["enabled_tools"] = [M4_TOOL]
        route["tools"] = {M4_TOOL: {"approval_mode": "approve"}}
    return route


def m4_observe(params):
    args = params.get("arguments")
    query = args.get("query") if isinstance(args, dict) else None
    return params.get("name") == M4_TOOL and isinstance(query, dict) and query.get("mode") in M4_MODES


def exact_m4_grant(ledger, tool, args):
    counter.require(m4_observe({"name": tool, "arguments": args}), "Preflight M4 request out of read-only scope")
    with counter.connect(ledger) as db, counter._transaction(db):
        phase, thread, _ = db.execute("SELECT * FROM phase063").fetchone()
        counter.require(phase == "setup" and thread and not db.execute(
            "SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(), "Preflight grant outside exclusive setup")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                          (phase, tool, inherited.exact_arguments(args), perf_counter_ns() + 120_000_000_000)).lastrowid


def audit(ledger, original):
    all_results = original(ledger)
    with counter.connect(ledger) as db:
        assigned = dict(db.execute("SELECT execution_id,server FROM execution_namespace_082"))
    attempts = all_results["model"]["attempts"]
    counter.require(set(assigned) == {row["execution_id"] for row in attempts}, "Actual receiver had unmetered identities")
    for row in attempts:
        origin = row["server"] = assigned[row["execution_id"]]
        if row["provider"] is not None:
            counter.require(row["provider"]["namespace"] == origin, "App/provider namespace mismatch")
    return all_results


def run_m4(spec):
    ledger = Path(spec["ledger"])

    def admit(db, namespace, frame, raw):
        allowed = m4_observe(frame["params"])
        if db.execute("SELECT phase FROM phase063").fetchone()[0] == "setup" and allowed:
            return inherited.request(db, namespace, frame, raw)
        return counter.admit(db, namespace, frame, raw, allowed=allowed)

    with patch.object(counter, "SERVER", COMPANION), patch.object(counter, "CAP", CAP), \
         patch.object(inherited.old.ordinary, "admit", admit), \
         patch.object(inherited.old.ordinary, "denials", lambda ident, reason: m6.denial(ledger, ident, reason)):
        return inherited.old.ordinary.relay(spec)


def entry(configuration):
    spec = json.loads(configuration.read_bytes())
    with patch.object(counter, "_state", provider_state):
        if spec["server"] == NATIVE:
            return m6.entry(configuration)
        if spec["server"] == COMPANION:
            return run_m4(spec)
        raise ValueError("Unexpected private provider namespace")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--config", required=True, type=Path)
    raise SystemExit(entry(cli.parse_args().config))
