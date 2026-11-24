"""Paired original A and one admissible Windows worker at the same offline MCP entrance."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import time

from evidence import HERE, PYTHON, RAW, SITE, SOURCE, add_product_path, digest, module, pin, read, save, verify_installed, write
from resources import Sampler, process_row
from spawn_worker import OneWorker, ParentDeadline, WorkerRejected, enough_transport_reserve


def trim_time(stats):
    return {k:v for k,v in stats.items() if k!="estimated_compute_ms_avoided"}


def cache_view(cache):
    return {"order":list(cache._measurements),"counts":trim_time(cache.stats()),
            "pair_bytes":cache._measurement_bytes}


class ArchivedCapture:
    """Read-only fixture connector. No prior answers or Blender operations."""
    timeout_s=30.0

    def __init__(self,capture):
        self.capture=capture
        self.name=None
        self.phase=None
        self.receipts=[]
        self.binding=None

    def select(self,name,phase):
        self.name,self.phase=name,phase
        self.binding=None
        return self.capture.request(name,phase)

    def capture_nearest_candidates(self,focal_id,deadline_ns,max_response_bytes,*,selector=None):
        started=time.perf_counter_ns()
        assert started<deadline_ns
        data=self.capture.packet(self.name,phase=self.phase)
        scene=data["capture"]
        rows={row["object_id"]:row["name"] for row in scene["meshes"]}
        actual=data["focal_id"]
        if selector is None:
            assert focal_id==actual
        elif "id" in selector:
            assert selector["id"]==actual
        else:
            assert selector["name"]==rows[actual]
        serialized=json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf8")
        assert len(serialized)<=max_response_bytes
        self.binding={"capture_sha256":digest(serialized),"generation":scene["capture_state"],
                      "focal_id":actual,"name_directory":rows,"scene_revision":scene["revision"]}
        elapsed=time.perf_counter_ns()-started
        self.receipts.append({"phase":self.phase,"capture_sha256":self.binding["capture_sha256"],
                  "generation":self.binding["generation"],"scene_revision":scene["revision"],"focal":rows[actual],
                  "frozen_capture_load_and_verify_ns":elapsed,"bytes":len(serialized),"deadline_ns":deadline_ns})
        return data


class RecordPath:
    def __init__(self,arm,np,live,query,cache_module,host,sampler):
        self.arm=arm
        self.np=np
        self.live=live
        self.query=query
        self.cache_module=cache_module
        self.host=host
        self.sampler=sampler
        self.owner=None
        self.qa_fault=None
        self.job_id=None
        self.current_pair=None
        self.pairs=[]
        self.lookups=[]
        self.old_kernel=query.measure_surface_proximity
        self.old_cache=cache_module.SpatialSceneCache.pair_measurement
        self.old_pair=query._surface_pair_measurement

    @contextlib.contextmanager
    def attach(self):
        funcs=(self.query,self.cache_module.SpatialSceneCache,self.query)
        targets=("measure_surface_proximity","pair_measurement","_surface_pair_measurement")
        def cache_wrapper(cache,left,right,compute,**options):
            return self.cache_call(cache,left,right,compute,**options)
        replace=(self.kernel,cache_wrapper,self.pair)
        old=(self.old_kernel,self.old_cache,self.old_pair)
        for scope,name,value in zip(funcs,targets,replace):
            setattr(scope,name,value)
        try:yield self
        finally:
            for scope,name,value in zip(funcs,targets,old):
                setattr(scope,name,value)

    def reset(self,request_id):
        self.job_id=request_id
        self.pairs=[]
        self.lookups=[]
        self.owner=OneWorker(self.sampler) if self.arm=="S1" else None

    def pair(self,left,right,cache,checkpoint,**options):
        assert self.current_pair is None
        detail={"left":left.object_id,"right":right.object_id}
        self.current_pair=detail
        begin=time.perf_counter_ns()
        try:
            result=self.old_pair(left,right,cache,checkpoint,**options)
            detail.update(result_valid=result.get("measurement_valid"),work=options["diagnostics"],
                          exact_rank_key=result.get("_exact_distance_sq"),distance_m=result.get("distance_m"),
                          unknown_reason=result.get("reason"),
                          pair_cache_bypass="key" not in detail)
            return result
        finally:
            detail["entire_pair_ns"]=time.perf_counter_ns()-begin
            self.pairs.append(detail)
            self.current_pair=None

    def cache_call(self,cache,left,right,compute,**options):
        original=self.old_cache
        if self.current_pair is None:
            return original(cache,left,right,compute,**options)
        met=self.cache_module
        with cache._lock:
            start=time.perf_counter_ns()
            key=met._digest(met._encode({"algorithm":options["algorithm_version"],"parameters":options.get("parameters") or {},
                      "focal":cache._measurement_mesh(left,surface_scan=options.get("_surface_scan",False)),
                      "reference":cache._measurement_mesh(right,surface_scan=options.get("_surface_scan",False))}))
            before=cache_view(cache)
            record={"key":key,"left":left.object_id,"right":right.object_id,
                    "before":before,"was_cached":key in cache._measurements,
                    "diagnostic_key_and_state_ns":time.perf_counter_ns()-start}
            self.current_pair["key"]=key
            self.lookups.append(record)
            try:
                result,hit=original(cache,left,right,compute,**options)
                assert hit is record["was_cached"]
                record.update(hit=hit,result_valid=result.get("measurement_valid"),error=None)
                return result,hit
            except Exception as error:
                record["error"]=type(error).__name__+":"+str(error)
                raise
            finally:
                after=cache_view(cache)
                record["after"]=after
                record["evictions"]=[old for old in before["order"] if old not in cache._measurements]
                row=cache._measurements.get(key)
                record["retained_payload_sha256"]=digest(row[0]) if row is not None else None
                record["retained_payload_bytes"]=len(row[0]) if row is not None else None

    def kernel(self,left,right,checkpoint,*,diagnostics=None,**options):
        assert self.current_pair is not None and self.host.binding is not None
        begin=time.perf_counter_ns()
        begin_cpu=time.process_time_ns()
        active=self.live._REQUEST_BUDGET.get()
        deadline=active["deadline"] if active else None
        use_worker=self.owner is not None and enough_transport_reserve(deadline,self.owner.process is not None)
        route="spawn" if use_worker else "serial_headroom_fallback" if self.owner else "serial_baseline"
        self.current_pair["kernel_route"]=route
        self.current_pair["deadline_hex"]=None if deadline is None else deadline.hex()
        try:
            if not use_worker:
                return self.old_kernel(left,right,checkpoint,diagnostics=diagnostics,**options)
            assert options=={"retain_exact_rank":True}
            binding={"request":self.job_id,"capture_sha256":self.host.binding["capture_sha256"],
                     "generation":self.host.binding["generation"],"scene_revision":self.host.binding["scene_revision"],
                     "left":left.object_id,"right":right.object_id,"pair_cache_key":self.current_pair.get("key")}
            try:
                fault=(self.qa_fault if self.owner.job_number==1 else None)
                result=self.owner.solve(self.np,left,right,binding,deadline,options,control=fault)
            except ParentDeadline as error:
                raise self.live.RequestBudgetError("expired",error.stage) from error
            except (WorkerRejected,EOFError,OSError) as error:
                raise ValueError("nearest_worker_result_unavailable:"+str(error)) from error
            if diagnostics is not None:
                diagnostics.update(result["work"])
                result["work"]=diagnostics
            return result
        finally:
            self.current_pair["compute_wall_ns"]=time.perf_counter_ns()-begin
            self.current_pair["compute_parent_cpu_ns"]=time.process_time_ns()-begin_cpu


def work_row(audit,rpc_id):
    records=[json.loads(line) for line in audit.read_bytes().splitlines()]
    t,=[v for v in records if v["event"]=="request_trace"
        and v["trace"]["annotations"].get("mcp_request_id")==rpc_id]
    obs=[v for v in records if v["event"]=="observe" and v.get("request_id")==t["trace"]["request_id"]]
    return t,obs


def phase_run(group,arm,phase,service,host,record,serve,sampler,folder):
    rpc=host.select(group,phase)
    rpc=dict(rpc,id=f"038-{group}-{phase}")
    if "method" not in rpc:
        raise ValueError("capture.request() must supply complete original MCP envelope")
    tx=json.dumps(rpc,ensure_ascii=True,separators=(",",":"),allow_nan=False)+"\n"
    folder.mkdir()
    write(folder/"REQUEST.jsonl",tx.encode("utf8"))
    sampler.set(phase=phase)
    record.reset(rpc["id"])
    capture_before=len(host.receipts)
    output=io.StringIO()
    source=io.StringIO(tx)
    cpu0=time.process_time_ns()
    opened=time.perf_counter_ns()
    receipt=None
    body=None
    complete_ns=None
    error=None
    try:
        serve(service,input_stream=source,output_stream=output)
        wire=output.getvalue()
        received=json.loads(wire)
        body=json.loads(received["result"]["content"][0]["text"])
        complete_ns=time.perf_counter_ns()
    except Exception as exc:
        error=type(exc).__name__+":"+str(exc)
        raise
    finally:
        try:
            if record.owner:
                record.owner.close()
        finally:
            end=time.perf_counter_ns()
            timed_cpu=time.process_time_ns()-cpu0
            write(folder/"RESPONSE.jsonl",output.getvalue().encode("utf8"))
            launches=None if record.owner is None else {"events":record.owner.events,
                            "counts":record.owner.counts,"cleanup":record.owner.close_receipt}
            result={"phase":phase,"arm":arm,"request":rpc["id"],"public":body,"error":error,
                    "capture_count":len(host.receipts)-capture_before,"host":host.receipts[capture_before:],
                    "work":record.pairs,"pair_cache_prefix":record.lookups,"worker":launches,
                    "assembled_business_ns":None if complete_ns is None else complete_ns-opened,
                    "lifecycle_to_join_ns":end-opened,"parent_cpu_ns":timed_cpu,
                    "closed_at_ns":end,"opened_at_ns":opened,"wire_decode_complete_ns":complete_ns}
            receipt=save(folder/"RUN.json",result)
    t,obs=work_row(service.audit_path,rpc["id"])
    save(folder/"AUDIT_BINDING.json",{"trace":t,"original_observations":obs})
    print(group,arm,phase,body["status"],flush=True)
    assert len(host.receipts)-capture_before==1
    assert body["status"]=="complete" and body["result_kind"]=="surface_nearest",body
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm",required=True,choices=("A","S1"))
    parser.add_argument("--group",required=True,choices=("D48","Assembly"))
    parser.add_argument("--tag",default="initial",choices=("initial","recovery_01"))
    args=parser.parse_args()
    assert sys.platform=="win32"
    mark=time.perf_counter_ns()
    installation=verify_installed()
    add_product_path()
    import numpy as np
    from human_eye_plugin import live_service, live_spatial_mcp, scene_cache, task_query
    imports=time.perf_counter_ns()-mark
    capture=module("_038_capture_reader",HERE/"capture.py")
    frozen=capture.load()
    group,args_arm=args.group,args.arm
    phases=("cold","warm","edited") if group=="D48" else ("cold","warm")
    assert all(phase in frozen["cases"][group]["phases"] for phase in phases)
    cast=RAW/"slots"/group/args.tag/args_arm
    cast.mkdir(parents=True,exist_ok=False)
    service_config=save(cast/"CONFIG.json",{"schema_version":"1.0","enabled":True,"observe_on_prompt":False,
        "project_root":str(SITE.resolve()),"state_file":str(cast/"STATE.json"),"audit_file":str(cast/"AUDIT.jsonl"),
        "request_budget_s":30.0,"expected_identity":{"source_sha256":SOURCE}})
    controller=int(os.environ.get("HE038_CONTROLLER_PID","0"))
    wrapper_pid=os.getppid() if controller and controller!=os.getppid() else None
    sampler=Sampler(launcher_pid=wrapper_pid)
    rows=[]
    service=None
    mark2=time.perf_counter_ns()
    try:
        host=ArchivedCapture(capture)
        service=live_service.LiveSpatialService(service_config["path"],host,production_mode=True)
        running=service.describe_runtime()
        assert running["source_sha256"]==SOURCE and running["source_file_count"]==143
        assert running["production_mode"] and running["identity_check"]["compatible"]
        save(cast/"STARTUP.json",{"identity":running,"pid":os.getpid(),"python":sys.executable,
             "install":installation,"scope":"real product service plus stock stdio codec on offline memory streams",
             "imports_and_install_recheck_ns":imports,"pre_business_setup_ns":time.perf_counter_ns()-mark2,
             "known_start_method":"spawn","owned_launcher_pid_if_redirected":wrapper_pid,"cpu_count":os.cpu_count(),"process_cpu_count_api":getattr(os,"process_cpu_count",lambda:None)(),
             "parent_initial_os_counters":process_row(os.getpid())})
        record=RecordPath(args_arm,np,live_service,task_query,scene_cache,host,sampler)
        with record.attach():
            for phase in phases:
                rows.append(phase_run(group,args_arm,phase,service,host,record,
                                      live_spatial_mcp.run_stdio_mcp_server,sampler,cast/phase))
    finally:
        data=sampler.close()
        save(cast/"RESOURCES.json",{"samples":data,"method":"serial time-bracketed working-set reads in one sampling interval",
              "interval_target_ms":10,"peak_is_sampled_not_sum_of_process_peaks":True,
              "peak_observed_bytes":max((row["simultaneous_working_set_sample_bytes"] or 0 for row in data),default=0),
              "parent_full_process_cpu_observed_ns":process_row(os.getpid())["process_cpu_ns"]})
    save(cast/"RESULT.json",{"group":group,"arm":args_arm,"rows":rows,"status":"pass",
         "process_total_after_import_anchor_ns":time.perf_counter_ns()-mark,
         "process_cpu_ns_before_summary":time.process_time_ns(),"worker_request_scope":True,
         "post_slot_active_children":[p.pid for p in mp.active_children()]})
    assert not mp.active_children()


if __name__=="__main__":
    mp.freeze_support()
    main()
