"""Measure the fixed ordinary tool sequence on the unmodified private GUI add-on."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
import json
import sys
import time
import traceback
import zlib
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture
import gui

PRIVATE = fixture.PRIVATE
old = fixture.module("_scoped_quality_034", fixture.PRIOR/"live.py")
wire = old.wire
wire.HERE, wire.PRIVATE, wire.CYCLE = HERE, PRIVATE, fixture.CYCLE
pin, read, save = fixture.pin, fixture.read, fixture.save
now = time.perf_counter_ns


def snapshot(owner, frozen, directory, label):
    started = now()
    capture = owner.run((HERE/"snapshot.py").read_text(encoding="utf8"), timeout_s=30)
    save(directory/(label+"_SNAPSHOT_RPC.json"), capture)
    assert capture["response"]["status"] == "success", capture["response"]
    prefix = "M6_035_CUSTODY:"
    line, = [line for line in capture["response"]["result"]["result"].splitlines() if line.startswith(prefix)]
    body = json.loads(line.removeprefix(prefix))
    assert body["application_background"] is False and body["main_thread"] is True
    assert body["pid"] == owner.pid
    assert Path(body["asset_copy"]).resolve().is_relative_to(owner.workspace.resolve())
    assert pin(body["asset_copy"])["sha256"] == frozen["asset"]["sha256"]
    assert all(body[key] == frozen[key] for key in ("frame","subframe","scale_length"))
    for name, expected in frozen["objects"].items():
        actual = body["objects"][name]
        assert all(old.same(actual[key], value) for key,value in expected.items()), (label, name)
    save(directory/(label+"_SNAPSHOT.json"), body)
    return body, now()-started


def business(client, requests, counts):
    rows = []
    for ask in requests:
        row = wire.prior.Client.observe(client, ask)
        closed = now()
        row["timing"]["body_decoded_ns"] = closed
        rows.append(row)
        counts.append(row)
        assert not row["tool_error"] and row["rpc_error"] is None, row["result"]
    return rows


def read_rpc(row, client, owner, arm, index):
    begin, end = (row["timing"][key] for key in ("started_ns","body_decoded_ns"))
    exchange, = [r for r in index if begin <= r["connect_started_ns"] <= end]
    assert exchange["peer"] == [owner.host,owner.port] and exchange["rx_complete"] and exchange["tx_complete"]
    folder = client.folder/"NATIVE_WIRE"
    tx, rx = (folder/exchange[key+"_file"] for key in ("tx","rx"))
    assert exchange["tx_bytes"] == tx.stat().st_size and exchange["rx_bytes"] == rx.stat().st_size
    raw = tx.read_bytes()
    command = "capture_source_region_pair" if arm=="A" else "capture_source_region_batch"
    assert json.loads(raw)["type"] == "execute_code" and command.encode() in raw
    outer = read(rx)
    assert outer["status"] == "success" and outer["result"]["executed"] is True
    output = outer["result"]["result"]
    assert output.startswith("HUMAN_EYE_BLENDER_MCP:") and output.endswith("\n")
    envelope = json.loads(output[len("HUMAN_EYE_BLENDER_MCP:"):])["result"]
    packet = envelope.get("capture",envelope)
    assert packet is not None, "original first and alternative box must include compact source"
    mid = row["timing"]["id"]
    return {"phase_clock":exchange, "aligned_host_command":command, "tx":pin(tx), "rx":pin(rx),
            "MCP_tx":pin(client.folder/(mid+".TX.bin")), "MCP_rx":pin(client.folder/(mid+".RX.bin")),
            "work":packet["work"], "stages":packet["stages"], "packet":packet}, raw


def facts(public, expected, binding):
    assert public["status"]=="complete" and public["read_only"] is True
    assert public["source_triangle_index_domain"]=="zero_based_object_local_current_evaluated_capture_triangle_rows"
    assert public["unit"]=="m" and public["coordinate_frame"]=="world" and public["direction_status"]=="measured"
    assert public["region_object"]==binding["target"] and public["reference_object"]==binding["reference"]
    direction = list(map(float, expected["direction_world"]))
    ref = {"world_box_m":expected["box_m"],"selected_triangle_count":expected["triangle_count"],
           "distance_m":expected["distance_m"],"point_a_m":expected["source_point_world_m"],
           "point_b_m":expected["reference_point_world_m"],"direction_a_to_b":direction,
           "source_triangle_a":min(expected["source_witness_triangle_ids"]),
           "source_triangle_b":min(expected["cube_witness_triangle_ids"])}
    for field, value in ref.items():
        assert old.same(public[field],value),(field,public[field],value)
    return ref


def verify(owner, arm, client, frozen, rows, before, expected_original=None):
    index = read(client.folder/"NATIVE_WIRE/INDEX.json")
    rpc_and_wires = [read_rpc(row,client,owner,arm,index) for row in rows]
    rpc, tx = zip(*rpc_and_wires,strict=True)
    loaded = read(client.folder/"LOADED.json")
    host_source = loaded["expected_host_sources"]["blender_host.py"]
    assert pin(host_source["path"])["sha256"]==host_source["sha256"]
    if expected_original is None:
        encoded_source = base64.b64encode(zlib.compress(Path(host_source["path"]).read_bytes()))
        assert encoded_source in tx[0], "first real exchange must bind actual worker source bytes"
    packets = [r["packet"] for r in rpc]
    bindings = [q["binding"] for q in packets]
    for binding in bindings:
        old.verify_binding(binding, frozen, loaded, frozen["target"], frozen["reference"])
        for role in ("target","reference"):
            name = binding[role]["name"]
            assert binding[role]["instance_id"]==before["objects"][name]["instance"]
    keys = ("document_epoch","host_source_sha256","target","reference","source_frame","world_matrices")
    assert all(bindings[0][key] == candidate[key] for candidate in bindings[1:] for key in keys)
    if expected_original is not None:
        assert expected_original["origin"] == bindings[0]
        assert all(r["work"]["to_mesh"]==0 for r in rpc)
    terminal = read(frozen["terminal"]["path"])
    source = {obj["name"]: obj["evaluated"] for obj in terminal["objects"]}
    if arm=="A":
        assert len(rpc)==2
        regions = [q["region"] for q in packets]
        refs = [q["reference"] for q in packets]
        bodies = [row["result"] for row in rows]
    else:
        assert len(rpc)==1
        batch = rows[0]["result"]
        assert batch["schema"]=="human-eye-source-region-scoped-batch-v1" and batch["status"]=="complete"
        assert batch["read_only"] is True and batch["execution_authority"] is False
        assert all(batch["binding"][key]==bindings[0][key] for key in keys)
        assert [r["index"] for r in batch["regions"]]==[0,1]
        assert [r["index"] for r in packets[0]["regions"]]==[0,1]
        bodies = batch["regions"]
        regions = [r["region"] for r in packets[0]["regions"]]
        refs = [packets[0]["reference"]]*2
        assert packets[0]["work"]["acquisition_cycles"]==packets[0]["work"]["reference_copies"]==1
    values = {}
    for label, public, region, reference in zip(frozen["labels"],bodies,regions,refs,strict=True):
        expected = frozen["regions"][label]
        values[label] = facts(public,expected,bindings[0])
        assert expected["threshold_met"] == (public["distance_m"]>=frozen["threshold_m"])
        old.verify_selection(region,reference,label,frozen,source)
    assert min(values,key=lambda label:values[label]["distance_m"])==frozen["nearer"]
    return {"status":"pass","source_native_rpc_count":len(rpc),"origin":bindings[0],"facts":values,
            "work":list(rpc),"resident_repeat":expected_original is not None}


def statistics(folder, quality, start_stats, end_stats):
    if not quality:
        return None
    rpc = quality["work"]
    stages = Counter()
    proof_cost = Counter()
    count = Counter()
    for request in rpc:
        stages.update({k: v["elapsed_ns"] for k,v in request["stages"].items() if "elapsed_ns" in v})
        count.update({k:v for k,v in request["work"].items() if type(v) is int})
        clock = request["phase_clock"]
        proof_cost["TCP_TX_bytes"]+=clock["tx_bytes"]
        proof_cost["TCP_RX_bytes"]+=clock["rx_bytes"]
        proof_cost["MCP_TX_bytes"]+=request["MCP_tx"]["bytes"]
        proof_cost["MCP_RX_bytes"]+=request["MCP_rx"]["bytes"]
        proof_cost["TCP_connect_to_decoded_ns"]+=clock["socket_end_ns"]-clock["connect_started_ns"]
        host_first = request["stages"]["directory_and_binding"]["started_ns"]
        host_last = max(v["closed_ns"] for v in request["stages"].values())
        assert clock["first_send_ns"] <= host_first <= host_last <= clock["last_receive_ns"]
        proof_cost["send_to_first_native_capture_stage_ns"]+=host_first-clock["first_send_ns"]
        proof_cost["last_native_stage_to_socket_receipt_ns"]+=clock["last_receive_ns"]-host_last
    trace_spans = Counter()
    for line in (folder/"client/AUDIT.jsonl").read_bytes().splitlines():
        entry=json.loads(line)
        if entry.get("event")!="request_trace":
            continue
        spans=entry["trace"]["spans"]
        if not any(s["name"].startswith("host.capture_source_region_") for s in spans):
            continue
        for span in spans:
            trace_spans[span["name"]]+=span["duration_ns"]
    snapshots=quality["custody"]
    return {"stages_ns":dict(stages),"work":dict(count),"TCP_MCP_and_host_gaps":dict(proof_cost),
            "product_spans_ns":dict(trace_spans),
            "business_CPU_s":{proc:end_stats[proc]["cpu_s"]-start_stats[proc]["cpu_s"] for proc in start_stats},
            "peak_working_set_after_business":{proc:sample["peak_working_set_bytes"] for proc,sample in end_stats.items()},
            "before_snapshot_ns":snapshots["before_ns"],"after_snapshot_ns":snapshots["after_ns"]}


def slot(folder, arm, frozen, support, window, repeat=False):
    began=now()
    folder.mkdir(parents=True)
    owner=client=None
    first_start=full=first=0
    errors, rows, repeat_rows, all_rows, closes = [],[],[],[],{}
    snapshots=before=end_stats=start_stats=None
    qa=None
    try:
        owner=gui.Owned(folder/"native",frozen["asset"],support,window)
        gui_ready=now()
        before,before_time=snapshot(owner,frozen,folder,"BEFORE")
        client=wire.Client(arm,folder/"client",owner,diagnostic=True)
        client.open()
        start_stats={"Blender":wire.counters(owner.pid),"product":wire.counters(client.worker.pid)}
        requests=frozen["requests_A"] if arm=="A" else [frozen["request_B"]]
        rows=business(client,requests,all_rows)
        first_start=rows[0]["timing"]["started_ns"]
        first=rows[0]["timing"]["body_decoded_ns"]
        full=rows[-1]["timing"]["body_decoded_ns"]
        end_stats={"Blender":wire.counters(owner.pid),"product":wire.counters(client.worker.pid)}
        if repeat:
            repeat_rows=business(client,requests,all_rows)
        after,after_time=snapshot(owner,frozen,folder,"AFTER")
        assert old.same(before,after)
        snapshots={"before_ns":before_time,"after_ns":after_time,"gui_ready_from_start_ns":gui_ready-began,
                   "unchanged_complete_scene_identity":True}
    except Exception:
        errors.append(traceback.format_exc())
    finally:
        for name,obj,closer in (("product",client,getattr(client,"finished",None)),
                                ("Blender",owner,getattr(owner,"close",None))):
            if obj is not None:
                mark=now()
                try:
                    closes[name]={"receipt":closer(),"elapsed_ns":now()-mark}
                except Exception:
                    errors.append(traceback.format_exc())
    closed=now()
    try:
        if not errors:
            qa=verify(owner,arm,client,frozen,rows,before)
            qa["custody"]=snapshots
            if repeat:
                qa["repeat"]=verify(owner,arm,client,frozen,repeat_rows,before,qa)
            save(folder/"QUALITY.json",qa)
    except Exception:
        errors.append(traceback.format_exc())
    data={"errors":errors,"status":"pass" if not errors else "fail","arm":arm,
          "tool_receipts":all_rows,"close":closes,"before_business_processes":start_stats,"after_business_processes":end_stats}
    if first_start:
        data.update(first_region_ns=first-first_start,complete_window_ns=full-first_start,
                    cold_through_reply_ns=full-began,cold_lifecycle_ns=closed-began,post_close_verify_ns=now()-closed)
    if not errors:
        try:
            data["metrics"]=statistics(folder,qa,start_stats,end_stats)
        except Exception:
            errors.append(traceback.format_exc())
            data["status"]="fail"
    save(folder/"SLOT.json",data)
    return {"arm":arm,"status":data["status"],"receipt":pin(folder/"SLOT.json"),
            **{k:data[k] for k in ("first_region_ns","complete_window_ns","cold_through_reply_ns","cold_lifecycle_ns") if k in data}}


def main():
    pa=argparse.ArgumentParser(description=__doc__)
    pa.add_argument("mode",choices=("preflight","measure","repeat","holdout"))
    pa.add_argument("tag")
    pa.add_argument("--window",type=Path,required=True)
    pa.add_argument("--offline",type=Path,required=True)
    pa.add_argument("--preflight",type=Path)
    pa.add_argument("--measure",type=Path)
    a=pa.parse_args()
    assert a.tag and Path(a.tag).name==a.tag
    dest=PRIVATE/"runs"/a.tag
    dest.mkdir(parents=True)
    sources={name:pin(HERE/name) for name in ("runtime_entry.py","native_wire.py","snapshot.py","gui.py","gui_worker.py","fixture.py","live.py")}
    builds={arm:pin(PRIVATE/"runtime"/arm/"BUILD.json") for arm in "AB"}
    offline=read(a.offline)
    assert offline["status"].lower()=="pass"
    assert all(offline["builds"][arm]==artifact for arm,artifact in builds.items())
    for key in ("repair","receipt","reproduction"):
        fixture.ver(offline[key])
    window=read(a.window)
    assert window["status"]=="available" and window["cycle_id"]==fixture.CYCLE
    case="holdout" if a.mode=="holdout" else "main"
    frozen=fixture.load(case)
    orders=fixture.ORDERS if a.mode=="measure" else ("BA",) if a.mode=="repeat" else ("AB",)
    if a.mode!="preflight":
        group=read(a.preflight)
        assert group["mode"]=="preflight" and group["status"]=="pass" and group["builds"]==builds
        assert group["sources"]==sources
    if a.mode=="holdout":
        qualified=read(a.measure)
        assert qualified["mode"]=="measure" and qualified["status"]=="pass" and qualified["performance_gate"]
    support=gui.prepare()
    save(dest/"RUN.json",{"cycle_id":fixture.CYCLE,"sources":sources,"builds":builds,"window":pin(a.window),
                        "offline":pin(a.offline),"orders":orders,"mode":a.mode,
                        "input":pin(PRIVATE/("holdout" if case=="holdout" else "inputs")/"FROZEN.json"),"support":support})
    mark=now()
    result={"status":"pass","mode":a.mode,"groups":[],"sources":sources,"builds":builds}
    for i,order in enumerate(orders,1):
        cells={arm:slot(dest/f"wave_{i:02d}"/arm,arm,frozen,support,window,repeat=a.mode=="repeat") for arm in order}
        result["groups"].append({"wave":i,"order":order,"arms":cells})
        print(a.mode,i,{arm:row["status"] for arm,row in cells.items()},flush=True)
        if any(row["status"]!="pass" for row in cells.values()):
            result["status"]="fail"
            break
    timings={}
    if result["status"]=="pass":
        for key in ("first_region_ns","complete_window_ns","cold_through_reply_ns","cold_lifecycle_ns"):
            groups=result["groups"]
            times={arm:[row["arms"][arm][key] for row in groups] for arm in "AB"}
            gains=[1-b/a for a,b in zip(times["A"],times["B"],strict=True)]
            timings[key]={"medians_ns":{arm:median(ts) for arm,ts in times.items()},
                          "gain":gains,"paired_median_gain":median(gains),"B_faster":sum(g>0 for g in gains)}
    score=timings.get("complete_window_ns",{})
    result.update(timings=timings,stage_wall_ns=now()-mark,
                  performance_gate=bool(a.mode=="measure" and result["status"]=="pass" and len(result["groups"])==6
                     and score.get("paired_median_gain",0)>=.10 and score.get("B_faster",0)>=5))
    save(dest/"RESULTS.json",result)
    return int(result["status"]!="pass")


if __name__=="__main__":
    raise SystemExit(main())
