"""Seal actual receipts, including a late response which must never be dispatched."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch import pin, put, read, check, need, verify, json


def sealed(root, digest, arm):
    state = verify(root, digest)
    home = root/"study"
    protocol = read(state["protocol"])
    records, answers, failures, cost = {}, {}, {}, {}
    for name in state["order"]:
        out = home/arm/name
        if arm=="matched" and name=="P26":
            need(not out.exists() and not out.with_suffix(".log").exists(), "late_dispatch")
            failures[name] = "no_valid_intent"
            continue
        done = pin(out.with_suffix(".done"))
        result = read(done)
        log = check(result["log"])
        records[name] = row = {p.relative_to(out).as_posix():pin(p) for p in out.rglob("*") if p.is_file()}
        closing = read(row["cold/BLENDER_CLOSED.json"])
        before = read(row["cold/BEFORE.json"])
        after = read(row["cold/AFTER.json"])
        need(closing["exit_code"]==0 and not closing["forced"] and
             closing["pid"]==before["pid"] and not before["dirty"] and
             after==dict(before, requests=after["requests"]), "unclean")
        cost[name] = done
        if result["code"]!=0:
            need(arm=="agent" and result["code"]==1 and after["requests"]==2 and
                 name in ("P02","P26") and "cold/workspace/m4_actual/RPC_01.json" in row
                 and "cold/workspace/m4_actual/RPC_02.json" not in row
                 and read(row["cold/workspace/M6.json"]) == dict(calls=0, records=[],
                     transport="in_process_live_spatial_mcp"), "unexpected_failure")
            interact = out/"interaction"
            late = (interact/"ANSWER.json").stat().st_mtime_ns > out.with_suffix(".done").stat().st_mtime_ns
            if name=="P26":
                need(late and b"no_decision" in log, "unproven_timeout")
                failures[name] = "timeout_before_answer"
                continue
            need(not late and b"not_an_object" in log and
                 row["interaction/ANSWER.json"] == protocol["original_answer"] and
                 read(protocol["control_only"])["choice"]==read(row["interaction/ANSWER.json"]),
                 "mismatched_answer")
            failures[name] = "string_envelope_rejected"
            answers[name] = protocol["control_only"]
        else:
            answers[name] = row["interaction/HOST.json"]
    raw = put(home/(arm.upper()+"_RAW.json"), records)
    return put(home/(arm.upper()+"_LOCK.json"), dict(frozen=digest, answers=answers,
              records=raw, terminals=cost, failures=failures, audit=pin(Path(__file__).resolve())))


if __name__=="__main__":
    print(json.dumps(sealed(Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3])))
