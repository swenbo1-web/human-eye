"""Meter one App business execution once, before an owned provider can dispatch it."""

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from time import perf_counter_ns, sleep

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_scene_find_local_pull_017"))
from budget import connect, snapshot

CAP = 12
SERVER = "human_eye"
_EXECUTION = re.compile(r"exec-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def require(condition, error):
    if not condition:
        raise ValueError(error)


@contextmanager
def _transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def initialize(ledger):
    """Install R1 annotations in an existing new, unarmed 12-call ledger."""
    with connect(ledger) as db:
        require(db.execute("SELECT cap, begin_ns, closed_ns FROM gate").fetchone() == (CAP, None, None),
                "r1_original_gate_not_available")
        db.executescript("""
            CREATE TABLE r1_thread (thread_id TEXT, turn_id TEXT);
            INSERT INTO r1_thread VALUES (NULL,NULL);
            CREATE TABLE attempts_r1 (
                ordinal INTEGER PRIMARY KEY, execution_id TEXT NOT NULL UNIQUE, tool TEXT NOT NULL,
                first_app_ns INTEGER NOT NULL, started_app_ns INTEGER, completed_app_ns INTEGER,
                app_status TEXT, relay_sequence INTEGER UNIQUE, model_group_id TEXT
            );
        """)


def bind_thread(ledger, thread_id):
    require(type(thread_id) is str and bool(thread_id), "r1_app_thread_identity_required")
    with connect(ledger) as db, _transaction(db):
        changed = db.execute("UPDATE r1_thread SET thread_id=? WHERE thread_id IS NULL", (thread_id,)).rowcount
        require(changed == 1, "r1_thread_already_bound")


def app_execution(frame):
    kind = frame.get("method")
    if kind not in ("item/started", "item/completed"):
        return None
    params = frame.get("params") or {}
    item = params.get("item") or {}
    if item.get("type") != "mcpToolCall" or item.get("server") != SERVER:
        return None
    execution = item.get("id")
    require(type(execution) is str and _EXECUTION.fullmatch(execution) is not None, "r1_app_exec_identity_unavailable")
    return execution, params.get("threadId"), params.get("turnId"), item.get("tool"), kind, item.get("status")


def relay_identity(frame):
    meta = frame["params"].get("_meta") or {}
    execution = meta.get("callId")
    if type(execution) is not str or _EXECUTION.fullmatch(execution) is None:
        return None
    timing = meta.get("x-codex-turn-metadata") or {}
    return execution, meta.get("threadId"), timing.get("turn_id"), meta.get("itemId")


def observe(ledger, stamp, frame):
    """Run on the actual App reader before delivering that observed frame to the driver."""
    found = app_execution(frame)
    if found is None:
        return
    execution, thread_id, turn_id, tool, kind, status = found
    with connect(ledger) as db, _transaction(db):
        expected, turn = db.execute("SELECT thread_id,turn_id FROM r1_thread").fetchone()
        require(expected and thread_id == expected and type(turn_id) is str and bool(turn_id) and type(tool) is str,
                "r1_app_exec_outside_bound_thread")
        if turn is None:
            db.execute("UPDATE r1_thread SET turn_id=?", (turn_id,))
        else:
            require(turn == turn_id, "r1_app_exec_outside_bound_turn")
        db.execute("INSERT OR IGNORE INTO attempts_r1(execution_id,tool,first_app_ns) VALUES(?,?,?)", (execution, tool, stamp))
        require(db.execute("SELECT tool FROM attempts_r1 WHERE execution_id=?", (execution,)).fetchone() == (tool,),
                "r1_app_exec_tool_changed")
        if kind == "item/started":
            db.execute("UPDATE attempts_r1 SET started_app_ns=COALESCE(started_app_ns,?) WHERE execution_id=?", (stamp, execution))
        else:
            db.execute("UPDATE attempts_r1 SET completed_app_ns=COALESCE(completed_app_ns,?),app_status=? WHERE execution_id=?",
                       (stamp, status, execution))


def _state(db, route):
    cap, began, deadline, closed = db.execute("SELECT cap,begin_ns,deadline_ns,closed_ns FROM gate").fetchone()
    thread, turn = db.execute("SELECT thread_id,turn_id FROM r1_thread").fetchone()
    require(cap == CAP, "r1_original_cap_changed")
    bound = route is not None and route[1] == thread and bool(route[2]) and (turn is None or route[2] == turn)
    found = (db.execute("SELECT ordinal,tool,relay_sequence FROM attempts_r1 WHERE execution_id=?",
                        (route[0],)).fetchone() if bound else None)
    if closed is not None:
        return "closed", deadline, found
    if began is None:
        return "not_open", deadline, found
    if perf_counter_ns() >= deadline:
        return "deadline", deadline, found
    if not bound:
        return "unbound_execution", deadline, None
    if found is None:
        return None, deadline, None
    if found[2] is not None:
        return "duplicate_execution", deadline, found
    if found[0] > CAP:
        return "budget", deadline, found
    return "admitted", deadline, found


def admit(db, namespace, frame, raw, *, allowed):
    """Gate the exact stdio request. An early provider waits for ordered App observation."""
    tool, ident = frame["params"]["name"], frame["id"]
    require(namespace == SERVER and type(tool) is str and type(ident) in (int, str), "r1_provider_envelope_invalid")
    route = relay_identity(frame)
    while True:
        with _transaction(db):
            reason, deadline, found = _state(db, route)
            if reason is not None:
                if reason == "admitted":
                    if found[1] != tool:
                        reason = "unbound_execution"
                    elif not allowed:
                        reason = "readonly_policy"
                entry = db.execute("""
                    INSERT INTO requests(namespace,wrapper_pid,request_id,tool,sha256,admitted,decided_ns,reason)
                    VALUES(?,?,?,?,?,?,?,?)
                """, (namespace, os.getpid(), json.dumps(ident), tool, sha256(raw).hexdigest(),
                      int(reason == "admitted"), perf_counter_ns(), reason)).lastrowid
                if found is not None and found[1] == tool and found[2] is None:
                    db.execute("UPDATE attempts_r1 SET relay_sequence=?,model_group_id=? WHERE ordinal=?",
                               (entry, route[3], found[0]))
                return entry, reason, deadline
        sleep(min(.010, max(0., (deadline - perf_counter_ns()) / 1_000_000_000)))


def accounting(ledger):
    budget = snapshot(ledger)
    by_sequence = {row["sequence"]: row for row in budget["requests"]}
    with connect(ledger) as db:
        db.row_factory = sqlite3.Row
        thread = dict(db.execute("SELECT * FROM r1_thread").fetchone())
        attempts = [dict(row) for row in db.execute("SELECT * FROM attempts_r1 ORDER BY ordinal")]
    for row in attempts:
        row["provider"] = by_sequence.pop(row["relay_sequence"], None)
    check = [row for row in attempts if (row["provider"] or {}).get("wire_sent_ns") is not None]
    require(len(check) <= CAP and all(row["ordinal"] <= CAP for row in check)
            and not any(row["wire_sent_ns"] is not None for row in by_sequence.values()), "r1_forwarded_outside_real_admission")
    return {"registered_cap": CAP, **thread, "attempts": attempts, "unique_combined_attempts": len(attempts),
            "actual_app_only_attempts": [row["execution_id"] for row in attempts if row["provider"] is None],
            "unbound_or_duplicate_relay_requests": list(by_sequence.values()), "forwarded": budget["forwarded"],
            "returned": budget["returned"], "additional_attempts_observed": max(0, len(attempts) - CAP),
            "relay_did_not_interrupt_app": True, "budget": budget["gate"]}
