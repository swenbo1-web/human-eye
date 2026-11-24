"""Reconcile already captured ordinary GUI/MCP receipts without replaying business requests."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

import run


def require_snapshot(name, value, fixture):
    assert value["background"] is False and value["main_thread"]
    assert run.pin(value["asset"])["sha256"] == fixture["asset"]["sha256"]
    assert (value["frame"], value["subframe"], value["scale"]) == (
        fixture["frame"], fixture["subframe"], fixture["scale"])
    directory = value["geometry"]
    assert {key for key, obj in directory.items() if obj["type"] == "MESH"} == set(fixture["expected"])
    for key, row in fixture["expected"].items():
        assert all(run.binary(directory[key][field]) == run.binary(expected) for field, expected in row.items()), key
    if name == "Yanyite":
        assert directory["Cube"]["visible"] is False


def work_summary(records):
    output = []
    for record in records:
        work = record["task_work"]
        sub = work.get("pairs", [])
        if isinstance(sub, dict):
            sub = sub.values()
        stages = {name: Counter() for name in ("surface_work", "closed_solid_work")}
        reused = Counter()
        for pair in sub:
            for name, total in stages.items():
                section = pair.get(name, {})
                total.update({k: v for k, v in section.items() if type(v) is int})
                reused.update(k for k, v in section.items() if v is True)
        output.append({"engine_invoked":record.get("engine_invoked"),
                       "scalars":{k:v for k,v in work.items() if k!="pairs"},
                       "counter_totals":{k:dict(v) for k,v in stages.items()},
                       "reuse_flags_true":dict(reused)})
    return output


def map_native_requests(folder, rows):
    log = folder / "native/GUI.stdout.txt"
    contents = log.read_text(encoding="utf-8", errors="replace")
    actual = Counter(re.findall(r"^Queued command: (\w+)$", contents, re.MULTILINE))
    qa = Counter(run.read(p)["request"]["type"] for p in (folder/"native/qa_wire").glob("*.json"))
    assert all(actual[k] >= v for k, v in qa.items()), (actual, qa)
    business = actual-qa
    assert business=={"execute_code":len(rows)}, (actual, qa)
    assert contents.count("Handler execution complete") == actual["execute_code"]
    return {"business_counts":dict(business), "QA_counts":dict(qa),
            "total_counts":dict(actual),"log":run.pin(log),
            "association":"ordered contiguous synchronous requests on the isolated owner, with QA before and after",
            "business_tcp_bytes":"unmeasured; no wiretap and no source change"}


def collect(folder, name, expected_source=run.SOURCE):
    data = run.fixture(name)
    original = run.read(folder/"RESULT.json")
    assert original["load"] == name
    before = run.read(folder/"BEFORE.json")
    after = run.read(folder/"AFTER.json")
    require_snapshot(name, before, data)
    require_snapshot(name, after, data)
    assert run.binary({k:v for k,v in before.items() if k!="resident"}) == run.binary(
        {k:v for k,v in after.items() if k!="resident"})
    for f in ("BEFORE", "AFTER"):
        qa = run.read(folder/(f+"_RPC.json"))
        assert qa["error"] is None and qa["endpoint"]["pid"]==before["pid"]
    assert original["closes"]["product"]["receipt"]==0
    gui_close = original["closes"]["GUI"]["receipt"]
    assert all(gui_close[field] for field in ("process_reaped","source_unchanged","owned_copy_unchanged","original_addon_unchanged"))
    assert gui_close["pid"]==before["pid"] and gui_close["status"]=="pass"
    assert not gui_close["released_port"]["any_listener"]
    assert not before["resident"] and len(after["resident"])==1
    start = run.read(folder/"client/STARTUP.json")
    identity = start["hello"]["result"]["_meta"]["human_eye"]
    assert identity["source_sha256"]==expected_source and identity["source_file_count"]==143
    assert identity["production_mode"]
    assert start["scoped_mode_advertised"] == (name=="Yanyite")
    ready = run.read(folder/"native/READY.json")
    rows = original["rows"]
    assert len(rows)==len(data["sequence"])
    for row,(step,request) in zip(rows,data["sequence"]):
        mid=row["timing"]["id"]
        wire=json.loads((folder/"client"/(mid+".TX.bin")).read_bytes())
        assert row["step"]==step and wire["method"]=="tools/call" and wire["params"]==request
    run.verify_answers(name,data,rows,before,expected_source)
    run.associate_raw(folder/"client",folder/"client/AUDIT.jsonl",start["actual_pid"],name,rows,expected_source)
    native_rpc = map_native_requests(folder,rows)
    for row in rows:
        t = row["timing"]
        assert row["request"]["bytes"]==t["tx_bytes"] and row["response"]["bytes"]==t["rx_bytes"]
        product = row["analysis"]
        accounted = (sum(s["exclusive_ns"] for s in product["spans"])-product["same_thread_measured_union_ns"])
        # Current receipts contain only same-thread, nested or disjoint spans.
        assert accounted==0, accounted
        assert t["business_ns"]>=product["recorded_trace_time_ns"]
        row["exclusive"] = history_exclusive(row)
        row["work_summary"] = work_summary(row["observe_records"])
        row["clock_residual_ns"] = t["business_ns"]-product["recorded_trace_time_ns"]
        row["clock_residual_scope"] = "difference of reported durations; includes client overhead and unclassified boundaries, no shared timestamps"
        row["first_usable_fact_ns"] = t["business_ns"]
        row["first_usable_fact_scope"] = "one nonstreaming receipt, first usable fact coincides with complete decode"
        row["native_business_requests"] = 1
        row["image_native_block_count"] = row["telemetry"]["annotations"]["mcp_native_image_block_count"]
        row.pop("observe_records")
    result = {
        "load":name,"status":"pass","identity":identity,"blender_ready":ready,
        "original_capture_result":run.pin(folder/"RESULT.json"),
        "original_harness_status":original["status"], "original_harness_errors":original["errors"],
        "scene_verified":{k:after[k] for k in ("asset","pid","scene","layer","frame","subframe","scale","background","main_thread")},
        "product_pid":start["actual_pid"],"native_rpc":native_rpc,"sequence_clocks":original["clocks"],
        "normal_shutdown":{"product_exit":0,"blender_exit":gui_close["exit_code"],"addon_stopped":gui_close["GUI_close_callback"]["stopped"],
                           "listener_released":True,"source_unchanged":True},
        "resident_after":after["resident"][0],
        "before":run.pin(folder/"BEFORE.json"),"after":run.pin(folder/"AFTER.json"),
        "host_internal_times":"existing resident counters for the full sequence only; no queue/serialization separation",
        "rows":rows}
    return result


def history_exclusive(row):
    groups = {
        "host":("host.capture","host.capture_source_region_pair"),
        "scene_checks":("scene.validate","scene.hash"),
        "product_work":("observation.surface_nearest","observation.task_facts","surface_proximity.rounded_source_membership"),
        "mcp_delivery":("mcp.content_encode","mcp.wire_encode","mcp.stdio_write"),
    }
    by_name = Counter()
    for span in row["analysis"]["spans"]:
        by_name[span["name"]] += span["exclusive_ns"]
    by_group = {k:sum(by_name[s] for s in g) for k,g in groups.items()}
    group_names = set().union(*groups.values())
    by_group["other_span_exclusive"] = sum(v for k,v in by_name.items() if k not in group_names)
    assert sum(by_group.values())==row["analysis"]["same_thread_measured_union_ns"]
    by_group["product_unclassified"] = row["analysis"]["trace_unclassified_ns"]
    return by_group


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--loads",nargs="+",choices=("D48","Yanyite","G60"),default=("D48","Yanyite","G60"))
    parser.add_argument("--source",default=run.SOURCE)
    args=parser.parse_args()
    assert Path(args.tag).name==args.tag
    root=run.RAW/"slots"/args.tag
    values=[collect(root/name,name,args.source) for name in args.loads]
    out=root/"RECONCILED.json"
    run.save(out,{"cycle_id":run.CYCLE,"status":"pass","scope":"analysis of immutable ordinary GUI capture; zero new requests","loads":values})
    print(json.dumps(run.pin(out),ensure_ascii=False))


if __name__=="__main__":
    main()
