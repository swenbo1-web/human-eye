"""One production connection, with separate exact operator actions and read-only model admission."""
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
import argparse
import json
import os
import sqlite3
import sys
from unittest.mock import patch


HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/name) for name in ("m6_plugin_refine_readonly_model_review_054_r1",
                                               "m6_plugin_refine_readonly_model_review_054")]
import counter054_r1 as counter
import readonly_relay054 as old
from relay054_r1 import denials


def exact_arguments(args):
    return json.dumps(args,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def init(ledger):
    counter.initialize(ledger)
    with counter.connect(ledger) as db:
        db.executescript("""
        CREATE TABLE phase063 (phase TEXT NOT NULL, thread TEXT, changed_ns INTEGER);
        INSERT INTO phase063 VALUES ('setup',NULL,NULL);
        CREATE TABLE grant063 (grant_id INTEGER PRIMARY KEY, phase TEXT NOT NULL, tool TEXT NOT NULL,
            canonical_args TEXT NOT NULL, due_ns INTEGER NOT NULL, sequence INTEGER UNIQUE);
        """)


def bind_operator(ledger, thread):
    with counter.connect(ledger) as db, counter._transaction(db):
        changed=db.execute("UPDATE phase063 SET thread=?,changed_ns=? WHERE thread IS NULL AND phase='setup'",
                           (thread,perf_counter_ns())).rowcount
        counter.require(changed==1,"063 operator thread must be bound once")


def allow_once(ledger, tag, tool, args):
    with counter.connect(ledger) as db,counter._transaction(db):
        phase,thread,_=db.execute("SELECT * FROM phase063").fetchone()
        op=args.get("op")
        rules={"setup": {"bind","preview","measure_sparse","review","view_preview"}, "post":{"revert","measure_sparse"}}
        valid=(tool=="human_eye_local_refine" and op in rules.get(phase,set()) or
               phase=="setup" and tool=="human_eye_scene_observe" and args.get("query",{}).get("mode")=="source_region")
        counter.require(thread and valid and not db.execute("SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(),
                        "063 exact direct grant out of scope or prior grant pending")
        if op in {"preview","revert"}:
            seen=db.execute("SELECT canonical_args FROM grant063 WHERE tool=? AND phase=?",(tool,phase)).fetchall()
            counter.require(not any(json.loads(row[0]).get("op")==op for row in seen),"063 actual mutation may only be granted once")
        return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                          (phase,tool,exact_arguments(args),perf_counter_ns()+90_000_000_000)).lastrowid


def transition(ledger, previous, next_phase):
    counter.require((previous,next_phase) in {("setup","formal"),("formal","post"),("setup","post")},"063 invalid phase change")
    with counter.connect(ledger) as db,counter._transaction(db):
        counter.require(not db.execute("SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone() and
                        not db.execute("SELECT 1 FROM requests WHERE admitted=1 AND wire_returned_ns IS NULL").fetchone(),
                        "063 cannot change authority while a request remains outstanding")
        count=db.execute("UPDATE phase063 SET phase=?,changed_ns=? WHERE phase=? AND thread IS NOT NULL",
                         (next_phase,perf_counter_ns(),previous)).rowcount
        counter.require(count==1,"063 invalid or repeated phase change")


def formal_read(params):
    if params.get("name")=="human_eye_local_refine":
        args=params.get("arguments")
        return type(args) is dict and args.get("op") in ("measure_sparse","measure","review","view_preview")
    return old.read_only(params)


def request(db, namespace, frame, raw):
    params=frame["params"]
    with counter._transaction(db):
        phase,thread,_=db.execute("SELECT * FROM phase063").fetchone()
        if phase!="formal":
            meta=params.get("_meta") or {}
            stamp=perf_counter_ns()
            grant=(db.execute("SELECT grant_id,due_ns FROM grant063 WHERE phase=? AND tool=? AND canonical_args=? AND sequence IS NULL",
                              (phase,params["name"],exact_arguments(params["arguments"]))).fetchone()
                   if thread and meta.get("threadId")==thread and "callId" not in meta and "x-codex-turn-metadata" not in meta else None)
            ok=grant is not None and stamp<grant[1]
            reason="operator_"+phase if ok else "readonly_policy"
            entry=db.execute("""INSERT INTO requests(namespace,wrapper_pid,request_id,tool,sha256,admitted,decided_ns,reason)
                             VALUES (?,?,?,?,?,?,?,?)""",(namespace,os.getpid(),json.dumps(frame["id"]),params["name"],
                             sha256(raw).hexdigest(),int(ok),stamp,reason)).lastrowid
            if ok:
                db.execute("UPDATE grant063 SET sequence=? WHERE grant_id=?",(entry,grant[0]))
            return entry,"admitted" if ok else reason,grant[1] if ok else None
    return counter.admit(db,namespace,frame,raw,allowed=formal_read(params))


def audit_ledger(ledger):
    with counter.connect(ledger) as db:
        db.row_factory=sqlite3.Row
        phase=dict(db.execute("SELECT * FROM phase063").fetchone())
        operator=[dict(row) for row in db.execute("SELECT * FROM grant063 ORDER BY grant_id")]
        gate=dict(db.execute("SELECT * FROM gate").fetchone())
        requests=[dict(row) for row in db.execute("SELECT * FROM requests ORDER BY sequence")]
    events={row["sequence"]:row for row in requests}
    for grant in operator:
        match=events.pop(grant["sequence"])
        counter.require(match["reason"]=="operator_"+grant["phase"] and match["tool"]==grant["tool"] and
                        match["wire_sent_ns"] is not None and match["wire_returned_ns"] is not None,
                        "063 carrier operator custody incomplete")
        grant["provider"]=match
        grant["arguments"]=json.loads(grant.pop("canonical_args"))
    formal=list(events.values())
    filtered={"gate":gate,"requests":formal,"admitted":sum(row["admitted"] for row in formal),
              "forwarded":sum(row["wire_sent_ns"] is not None for row in formal),
              "returned":sum(row["wire_returned_ns"] is not None for row in formal)}
    with patch.object(counter,"snapshot",return_value=filtered):
        measured=counter.accounting(ledger)
    return {"final_phase":phase,"all":requests,"operator":operator,"model":measured,
            "operator_request_count":len(operator),"model_request_count":measured["unique_combined_attempts"]}


def command(work, cfg, python):
    ordinary=old.command(work,cfg,python)
    ordinary["args"][4]=str(Path(__file__).resolve())
    return ordinary


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    args=p.parse_args()
    old.ordinary.admit,old.ordinary.denials=request,denials
    raise SystemExit(old.ordinary.relay(json.loads(args.config.read_bytes())))
