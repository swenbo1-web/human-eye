"""A per-slot, process-shared admission budget enforced before downstream stdio."""
from __future__ import annotations

import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
import sqlite3
from time import perf_counter_ns

CAP = 30
DURATION_NS = 540 * 10**9


@contextmanager
def connect(path):
    db = sqlite3.connect(Path(path).resolve(strict=True).as_uri() + "?mode=rw",
                         uri=True, isolation_level=None, timeout=5)
    try:
        yield db
    finally:
        db.close()


def new(path, slot, cap=CAP):
    path = Path(path)
    if type(cap) is not int or not 1 <= cap <= CAP:
        raise ValueError("invalid_tool_budget")
    with path.open("xb"):
        pass
    with connect(path) as db:
        db.executescript("""
            CREATE TABLE gate (
              slot TEXT PRIMARY KEY, cap INTEGER NOT NULL, begin_ns INTEGER,
              deadline_ns INTEGER, closed_ns INTEGER
            );
            CREATE TABLE requests (
              sequence INTEGER PRIMARY KEY, namespace TEXT NOT NULL,
              wrapper_pid INTEGER NOT NULL, request_id TEXT NOT NULL,
              tool TEXT NOT NULL, sha256 TEXT NOT NULL, admitted INTEGER NOT NULL,
              decided_ns INTEGER NOT NULL, reason TEXT NOT NULL,
              wire_sent_ns INTEGER, wire_returned_ns INTEGER
            );
        """)
        db.execute("INSERT INTO gate(slot, cap) VALUES (?,?)", (slot, cap))
    return path


def arm(path, begin_ns, deadline_ns):
    if type(begin_ns) is not int or type(deadline_ns) is not int or not 0 < deadline_ns - begin_ns <= DURATION_NS:
        raise ValueError("invalid_absolute_tool_deadline")
    with connect(path) as db:
        changed = db.execute("""
          UPDATE gate SET begin_ns=?, deadline_ns=?
          WHERE begin_ns IS NULL AND closed_ns IS NULL
        """, (begin_ns, deadline_ns)).rowcount
    if changed != 1:
        raise RuntimeError("slot_admission_already_armed_or_closed")


def close(path):
    with connect(path) as db:
        db.execute("UPDATE gate SET closed_ns=? WHERE closed_ns IS NULL", (perf_counter_ns(),))


def admit(db, namespace, frame, raw):
    tool, ident = frame["params"]["name"], frame["id"]
    if not isinstance(tool, str) or type(ident) not in (int, str):
        raise ValueError("invalid_tool_call_envelope")
    try:
        db.execute("BEGIN IMMEDIATE")
        (cap, start, ends, stopped), = db.execute("SELECT cap,begin_ns,deadline_ns,closed_ns FROM gate")
        admitted, = db.execute("SELECT COUNT(*) FROM requests WHERE admitted=1").fetchone()
        stamp = perf_counter_ns()
        if stopped is not None:
            reason = "closed"
        elif start is None or stamp < start:
            reason = "not_open"
        elif stamp >= ends:
            reason = "deadline"
        elif admitted >= cap:
            reason = "budget"
        else:
            reason = "admitted"
        entry = db.execute("""
          INSERT INTO requests(namespace,wrapper_pid,request_id,tool,sha256,admitted,decided_ns,reason)
          VALUES(?,?,?,?,?,?,?,?)
        """, (namespace, os.getpid(), json.dumps(ident), tool, hashlib.sha256(raw).hexdigest(),
              int(reason == "admitted"), stamp, reason)).lastrowid
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
    return entry, reason, ends


def record_wire(db, seq, stamp, sent=False):
    db.execute("UPDATE requests SET " + ("wire_sent_ns" if sent else "wire_returned_ns") +
               "=? WHERE sequence=?", (stamp, seq))


def snapshot(path):
    with connect(path) as db:
        db.row_factory = sqlite3.Row
        gate, = [dict(row) for row in db.execute("SELECT * FROM gate")]
        events = [dict(row) for row in db.execute("SELECT * FROM requests ORDER BY sequence")]
    actual = sum(r["wire_sent_ns"] is not None for r in events)
    decisions = sum(r["admitted"] for r in events)
    assert actual <= decisions <= gate["cap"]
    assert all(r["wire_sent_ns"] is None or r["admitted"] for r in events)
    return {"gate": gate, "requests": events, "admitted": decisions, "forwarded": actual,
            "budget_rejects": sum(r["reason"] == "budget" for r in events),
            "returned": sum(r["wire_returned_ns"] is not None for r in events)}
