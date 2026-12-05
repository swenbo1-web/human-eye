"""Bind the nested ordinary M4 wire to its actual admitted M6 request."""
from contextlib import contextmanager
from hashlib import sha256
import json
import sqlite3
from time import perf_counter_ns


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def connect(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.execute("PRAGMA busy_timeout=5000")
    return db


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialize(path):
    with connect(path) as db:
        db.executescript("""
            CREATE TABLE m6_parent_083 (
                sequence INTEGER PRIMARY KEY REFERENCES requests(sequence),
                route TEXT NOT NULL, opened_ns INTEGER NOT NULL, deadline_ns INTEGER NOT NULL,
                closed_ns INTEGER
            );
            CREATE UNIQUE INDEX one_active_parent_083 ON m6_parent_083(route) WHERE closed_ns IS NULL;
            CREATE TABLE m4_business_083 (
                ordinal INTEGER PRIMARY KEY, parent INTEGER NOT NULL REFERENCES m6_parent_083(sequence),
                wrapper_pid INTEGER NOT NULL, request_id TEXT NOT NULL, mode TEXT NOT NULL,
                request_sha256 TEXT NOT NULL, checked_ns INTEGER NOT NULL, admitted INTEGER NOT NULL,
                reason TEXT NOT NULL, sent_ns INTEGER, reply_ns INTEGER, reply_sha256 TEXT
            );
        """)


def nested_formal_count(db):
    return db.execute("""SELECT COUNT(*) FROM m4_business_083 b
        JOIN requests r ON b.parent=r.sequence WHERE b.admitted=1 AND r.reason='admitted'""").fetchone()[0]


def formal_outer_count(db):
    return db.execute("SELECT COUNT(*) FROM requests WHERE admitted=1 AND reason='admitted'").fetchone()[0]


@contextmanager
def parent(path, route, request, deadline_ns):
    digest = sha256(request).hexdigest()
    with connect(path) as db, transaction(db):
        matches = db.execute(
            "SELECT sequence,reason FROM requests WHERE sha256=? AND admitted=1 AND namespace='human_eye'", (digest,)).fetchall()
        require(len(matches) == 1 and matches[0][1] in ("admitted", "operator_setup"),
                "Nested observation requires its uniquely admitted ordinary M6 request")
        sequence, reason = matches[0]
        if reason == "operator_setup":
            grant = db.execute("SELECT due_ns FROM grant063 WHERE sequence=?", (sequence,)).fetchone()
            require(grant and deadline_ns is None, "Nested setup lacks the original exact setup admission")
            deadline_ns = grant[0]
        now = perf_counter_ns()
        require(deadline_ns is not None and deadline_ns > now, "Parent ordinary scene deadline elapsed")
        db.execute("INSERT INTO m6_parent_083 VALUES(?,?,?,?,NULL)", (sequence, route, now, deadline_ns))
    try:
        yield sequence
    finally:
        with connect(path) as db, transaction(db):
            closed = db.execute("UPDATE m6_parent_083 SET closed_ns=? WHERE sequence=? AND closed_ns IS NULL",
                                (perf_counter_ns(), sequence)).rowcount
            require(closed == 1, "Missing paired parent close")


def reserve(path, route, raw, process, ident, mode, allowed):
    with connect(path) as db, transaction(db):
        bound = db.execute("""SELECT p.sequence,p.deadline_ns,r.reason
            FROM m6_parent_083 p JOIN requests r USING(sequence) WHERE p.route=? AND p.closed_ns IS NULL""", (route,)).fetchone()
        require(bound is not None, "Nested stock business requires an active parent")
        sequence, deadline, parent_reason = bound
        now = perf_counter_ns()
        gate = db.execute("SELECT cap,deadline_ns,closed_ns FROM gate").fetchone()
        if not allowed:
            reason = "unsupported_nested_request"
        elif now >= deadline or parent_reason == "admitted" and (gate[1] != deadline or gate[2] is not None):
            reason = "deadline"
        elif parent_reason == "admitted" and formal_outer_count(db) + nested_formal_count(db) >= gate[0]:
            reason = "budget"
        else:
            reason = "admitted"
        ordinal = db.execute("""INSERT INTO m4_business_083
            (parent,wrapper_pid,request_id,mode,request_sha256,checked_ns,admitted,reason)
            VALUES(?,?,?,?,?,?,?,?)""",
            (sequence, process, json.dumps(ident), mode, sha256(raw).hexdigest(), now, int(reason == "admitted"), reason)).lastrowid
        return ordinal, deadline, reason


def sent(path, ordinal, deadline, *, clock=perf_counter_ns):
    with connect(path) as db, transaction(db):
        stamp = clock()
        if stamp >= deadline:
            db.execute("UPDATE m4_business_083 SET admitted=0,reason='deadline' WHERE ordinal=? AND sent_ns IS NULL",
                       (ordinal,))
            return False
        require(db.execute("UPDATE m4_business_083 SET sent_ns=? WHERE ordinal=? AND admitted=1 AND sent_ns IS NULL",
                           (stamp, ordinal)).rowcount == 1, "Nested M4 attempted to dispatch one reservation twice")
        return True


def returned(path, ordinal, data):
    with connect(path) as db, transaction(db):
        require(db.execute("""UPDATE m4_business_083 SET reply_ns=?,reply_sha256=?
            WHERE ordinal=? AND sent_ns IS NOT NULL AND reply_ns IS NULL""",
            (perf_counter_ns(), sha256(data).hexdigest(), ordinal)).rowcount == 1, "Unbound nested M4 response")


def snapshot(path):
    with connect(path) as db:
        db.row_factory = sqlite3.Row
        parents = [dict(row) for row in db.execute("""SELECT p.*,r.sha256 AS outer_sha256,r.reason AS scope
            FROM m6_parent_083 p JOIN requests r USING(sequence) ORDER BY sequence""")]
        requests = [dict(row) for row in db.execute("SELECT * FROM m4_business_083 ORDER BY ordinal")]
        cap, = db.execute("SELECT cap FROM gate").fetchone()
        outer = formal_outer_count(db)
        nested = nested_formal_count(db)
    require(outer + nested <= cap and all(p["closed_ns"] is not None for p in parents),
            "Formal combined business exceeded the fixed total, or a parent remained active")
    formal = {row["sequence"] for row in parents if row["scope"] == "admitted"}
    return {"cap": cap, "formal_outer_admitted": outer, "formal_nested_admitted": nested,
            "formal_nested_sent": sum(r["parent"] in formal and r["sent_ns"] is not None for r in requests),
            "formal_nested_replied": sum(r["parent"] in formal and r["reply_ns"] is not None for r in requests),
            "parents": parents, "nested_calls": requests}
