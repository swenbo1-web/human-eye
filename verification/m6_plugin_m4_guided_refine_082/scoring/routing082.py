"""Account for stock-provider sends and side-host QAs separately from model budget."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from nomination082 import ROOT, pin, read, save, wire


def nanoseconds(intervals):
    merged=[]
    for begin,end in sorted(intervals):
        if not merged or begin > merged[-1][1]:
            merged.append([begin,end])
        else:
            merged[-1][1]=max(merged[-1][1],end)
    return sum(end-begin for begin,end in merged)


def line_ids(path, method=None):
    if not path.is_file():
        return {}
    parts={}
    for _,row,line in wire.lines(path):
        if "id" in row and row["id"] is not None and (method is None or row.get("method")==method):
            parts.setdefault(row["id"],[]).append(sha256(line).hexdigest())
    return parts


def stock(leaf, ledger):
    path=leaf/"m4_runtime/stock_wire"
    if not path.is_dir():
        return []
    admitted=[event for event in ledger.get("attempts",[]) if (event.get("provider") or {}).get("wire_sent_ns") is not None]
    rows=[]
    for folder in sorted(entry for entry in path.iterdir() if entry.is_dir()):
        server=folder.name.rsplit("_",1)[0]
        records=folder/"BUSINESS.jsonl"
        tx=line_ids(folder/"STOCK_TX.jsonl","tools/call")
        rx=line_ids(folder/"STOCK_RX.jsonl")
        bucket=[]
        for _,row,_ in wire.lines(records) if records.is_file() else ():
            ident=row["request_id"]
            matches=[event for event in admitted if event.get("server") == server and
                     (event.get("provider") or {}).get("wire_sent_ns",-1)<=row["started_ns"]<=
                     ((event.get("provider") or {}).get("wire_returned_ns") or row["published_ns"])]
            bucket.append({**row,"stock_transmit_wire_exact":row["parameter_sha256"] in tx.get(ident,[]),
                           "stock_response_wire_exact":row.get("stock_reply_sha256") in rx.get(ident,[]),
                           "matched_model_execution_ids":[event["execution_id"] for event in matches],
                           "provider_stock_ns":row["stock_returned_ns"]-row["stock_sent_ns"] if row["stock_returned"] else None,
                           "route_before_stock_ns":row["stock_sent_ns"]-row["started_ns"] if row["stock_sent"] else None})
        close=folder/"STOCK_CLOSE.json"
        rows.append({"namespace":server,"source":pin(records) if records.is_file() else None,
                     "close":pin(close) if close.is_file() else None,"records":bucket,
                     "counts":{"paired_wrappers_reached":len(bucket),"stock_sends":sum(row["stock_sent"] for row in bucket),
                               "stock_replies":sum(row["stock_returned"] for row in bucket),
                               "actual_wire_exact_sends":sum(row["stock_transmit_wire_exact"] for row in bucket),
                               "actual_wire_exact_replies":sum(row["stock_response_wire_exact"] for row in bucket),
                               "unique_model_admission_matches":sum(len(row["matched_model_execution_ids"])==1 for row in bucket)},
                     "aggregate_stock_ns":sum(row["provider_stock_ns"] or 0 for row in bucket),
                     "aggregate_pre_dispatch_ns":sum(row["route_before_stock_ns"] or 0 for row in bucket)})
    return rows


def same_scene_checks_for_sends(routes, checks):
    if checks is None:
        return []
    proven=[]
    for route in routes:
        if route["namespace"]!="m4":
            continue
        for row in route["records"]:
            begin = row["started_ns"]
            end = row.get("stock_sent_ns",row["published_ns"])
            related = [entry for entry in checks["roundtrips"] if entry["label"].startswith("precheck_")
                       and begin<=entry["start_ns"]<=entry["end_ns"]<=end]
            matching = [entry["owner"] for entry in related if entry["success"] and entry["file_identity_matches_initial"]]
            proven.append({"request_id":row["request_id"],"model_execution_ids":row["matched_model_execution_ids"],
                           "actual_call_forwarded_to_m4":row["stock_sent"],"by_owner":related,
                           "two_distinct_fresh_matching_sources":sorted(matching)==["editing","observation"],
                           "elapsed_before_stock_ns":end-begin})
    return proven


def qa_roundtrips(leaf,result):
    root=leaf/"m4_runtime"
    source=root/"BINDING.json"
    if not source.is_file():
        return None
    binding=read(source)
    established=binding["initial_native_scene"]
    entries=[]
    for path in (root/"qa_wire").glob("*.json"):
        row=read(path)
        value=row.get("actual") or {}
        text=(value.get("result") or {}).get("result")
        result_text=text.strip() if isinstance(text,str) else None
        label=row["label"]
        owner = next((role for role in ("editing","observation") if binding[role]["pid"]==row["pid"]
                      and binding[role]["port"]==row["port"] and binding[role]["file"]==row["file"]),None)
        if owner is None:
            raise ValueError(f"Side-host receipt lost its PID, port, or file binding: {path}")
        tx,rx=path.with_suffix(".TX.bin"),path.with_suffix(".RX.bin")
        actual_wire=rx.read_bytes()
        if actual_wire and json.loads(actual_wire)!=row["actual"]:
            raise ValueError(f"Native QA raw response disagrees with own receipt: {path}")
        entries.append({"label":label,"owner":owner,"start_ns":row["started_ns"],"end_ns":row["done_ns"],
                "duration_ns":row["done_ns"]-row["started_ns"],"source":pin(path),"tx":pin(tx),"rx":pin(rx),
                "success":value.get("status")=="success" and (value.get("result") or {}).get("executed") is True,
                "native_digest":result_text if label.startswith("precheck_") else None,
                "file_identity_matches_initial":result_text==established if label.startswith("precheck_") else None,
                "phase":"model_shared_window" if result.get("starts") is not None and row["started_ns"]>=result["starts"] else "before_model_or_separate_setup"})
    entries.sort(key=lambda row:row["start_ns"])
    return {"binding":pin(source),"two_leases":{role:binding[role] for role in ("editing","observation")},
            "initial_native_digest":established,"checks_by_label":dict(Counter(row["label"] for row in entries)),
            "roundtrips":entries,"sum_ns":sum(row["duration_ns"] for row in entries),
            "union_ns":nanoseconds((row["start_ns"],row["end_ns"]) for row in entries)}


def slot_costs(leaf, result=None, ledger=None):
    result=result if result is not None else read(leaf/"RESULT.json")
    state=leaf/"COMBINED_BUSINESS_ATTEMPTS.json"
    ledger=ledger if ledger is not None else (read(state) if state.is_file() else {})
    window=leaf/"MODEL_WINDOW.json"
    phase={**result,"starts":read(window)["begin_ns"] if window.is_file() else None}
    targets={entry.name:pin(entry) for entry in (leaf/"PHASE_AND_BUDGET.json",leaf/"RESULT.json",state,window) if entry.is_file()}
    routes=stock(leaf,ledger)
    checks=qa_roundtrips(leaf,phase)
    return {"slot":str(leaf),"status":result.get("status"),"standalone_wall_ns":result.get("wall_ns"),
            "host_ready_ns":result.get("host_ready_ns"),"stdio_ready_ns":result.get("stdio_ready_ns"),"calls":result.get("calls"),
            "actual_admitted_model_dispatches":ledger.get("forwarded"),"actual_returned_model_dispatches":ledger.get("returned"),
            "namespace_admitted_model_counts":dict(Counter(event.get("server") for event in ledger.get("attempts",[])
                     if (event.get("provider") or {}).get("wire_sent_ns") is not None)),"actual_stock_routes":routes,
            "actual_two_lease_native_qa":checks,"before_each_actual_m4_dispatch":same_scene_checks_for_sends(routes,checks),"sources":targets}


if __name__ == "__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    separate=[path.parent for lane in ("engineering","consumer") for path in (ROOT/lane).glob("*/*/RESULT.json")
              if not path.parent.parent.name.startswith("formal_")]
    save(args.out,{"setup_and_engineering":{leaf.relative_to(ROOT).as_posix():slot_costs(leaf) for leaf in sorted(separate)}})
