"""033 A/B/C/D complete ordinary offline scan sequences and paired matrix.

science runs before the parent seals NUMERICAL_GATE; measure needs that gate.
C uses B unchanged and pays for an extra ordinary maximum-threshold visit.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import queue
from statistics import median
import subprocess
import sys
import threading
import time
import traceback

HERE=Path(__file__).resolve().parent
PRIVATE=HERE/"private"
ARMS=("A","B","C","D")
ORDERS=("ABCD","BADC","CDAB","DCBA","ACDB","BDCA")
TAUS=(.002,.001,.003,.004)
BUDGET=30.

def load_module(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m

old=load_module("_frozen033_client027",HERE.parent/"m6_bounded_surface_scan_027/driver.py")
inputs=load_module("_frozen033_inputs",HERE/"inputs.py")
artifact,save,read,counters=inputs.artifact,inputs.save,lambda p:json.loads(Path(p).read_bytes()),old.counters

def verify(ref):inputs.verify(ref)

def verify_freeze(value):
    if isinstance(value,dict):
        if {"path","bytes","sha256"}<=value.keys():verify(value)
        else:
            for item in value.values():verify_freeze(item)
    elif isinstance(value,list):
        for item in value:verify_freeze(item)

def owned_process_times(worker):
    """Read the owned Windows process handle, including after wait/reap."""
    import ctypes
    from ctypes import wintypes
    values=[wintypes.FILETIME()for _ in range(4)]
    call=ctypes.windll.kernel32.GetProcessTimes
    call.argtypes=[wintypes.HANDLE]+[ctypes.POINTER(wintypes.FILETIME)]*4
    call.restype=wintypes.BOOL
    if not call(int(worker._handle),*[ctypes.byref(v)for v in values]):
        raise OSError(ctypes.get_last_error(),"owned process GetProcessTimes failed")
    ticks=[(v.dwHighDateTime<<32)|v.dwLowDateTime for v in values]
    return dict(creation_filetime=ticks[0],exit_filetime=ticks[1],kernel_100ns=ticks[2],user_100ns=ticks[3],CPU_s=(ticks[2]+ticks[3])/1e7,
                binding="owned Popen handle; never PID lookup after exit")

def binary(x):
    if type(x)is float:return {"binary64":x.hex()}
    if isinstance(x,list):return [binary(v)for v in x]
    if isinstance(x,dict):return {k:binary(v)for k,v in x.items()}
    return x

def public(body):
    d=deepcopy(body);d.pop("trace_id",None);d["binding"].pop("runtime_source_sha256",None)
    return binary(d)

class Client(old.Client):
    def __init__(self,arm,folder,scene,archive,sha,proofs):
        self.folder=folder;folder.mkdir(parents=True)
        runtime_arm="B"if arm=="C"else arm
        runtime=(PRIVATE/"runtime"/runtime_arm/"repo").resolve(strict=True)
        self.arm=arm;self.audit=folder/"AUDIT.jsonl";self.config=folder/"CONFIG.json"
        save(self.config,dict(schema_version="1.0",enabled=True,observe_on_prompt=False,project_root=str(runtime),
            state_file=str(folder/"STATE.json"),audit_file=str(self.audit),request_budget_s=BUDGET,
            blender=dict(host="127.0.0.1",port=9,timeout_s=BUDGET)))
        self.stderr=(folder/"STDIO.stderr").open("xb")
        args=[str(Path(sys._base_executable).resolve()),"-I","-B","-X","utf8",str(HERE/"runtime_entry.py"),
            str(runtime),str(self.config),str(archive),str(Path(sys.prefix)/"Lib/site-packages"),sha,scene,arm]
        if proofs:args.append("--proofs")
        env={k:v for k,v in os.environ.items()if not k.upper().startswith(("HUMAN_EYE_","PYTHON"))}
        env.update({k:"1"for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS")})
        self.responses=queue.Queue();self.seq=0;self.wire=[];self.started=time.perf_counter_ns()
        self.worker=subprocess.Popen(args,cwd=runtime,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.stderr,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.reader=threading.Thread(target=self.receive,daemon=True);self.reader.start()

def request(tau,detail):
    return dict(name=old.TOOL,arguments=dict(include_image=False,query=dict(mode="surface_scan",threshold_m=tau),
        response_detail=detail,session_id="M6-SCAN-LOWER-BOUND-033"))

def summarize_work(work):
    operations={}
    for pair in work.get("pairs",{}).values():
        for key,value in pair.get("surface_work",{}).items():
            if type(value)is int:operations[key]=operations.get(key,0)+value
    return dict(operations=operations,**{k:v for k,v in work.items()if k not in ("pairs","dispositions")})

def sequence(arm,folder,scene,detail,manifest,*,proofs=False):
    mark=time.perf_counter_ns();cpu=time.process_time_ns()
    peer=Client(arm,folder,scene,inputs.DEFAULT,artifact(inputs.DEFAULT)["sha256"],proofs)
    rows=[];error=None;close=None
    try:
        peer.initialize()
        stages=(.004,.002,.001,.003)if arm=="C"else TAUS
        for tau in stages:
            row=peer.observe(request(tau,detail));decoded=time.perf_counter_ns()
            timing=row["timing"];timing["wire_decoded_closed_ns"]=timing["closed_ns"]
            timing.update(closed_ns=decoded,client_full_ns=decoded-timing["started_ns"],process_to_receipt_ns=decoded-peer.started)
            row.update(kind="requested",threshold_m=tau,logical_stage=TAUS.index(tau),
                C_uses_declared_max_first=arm=="C"and tau==.004)
            rows.append(row)
            assert not row["tool_error"] and row["rpc_error"] is None,(scene,arm,tau,row["result"])
    except Exception:error=traceback.format_exc()
    finally:
        end_resources=counters(peer.worker.pid)
        code=peer.close();close=read(folder/"CLOSE.json")
        final_times=owned_process_times(peer.worker)
    events=old.helpers.events(peer.audit)if peer.audit.exists()else []
    observed=[e for e in events if e.get("event")=="observe"]
    if len(observed)!=len(rows):error=(error or "")+f"\naudit count {len(observed)} != {len(rows)}"
    for row,event in zip(rows,observed):row["work"]=event["task_work"]
    replay=read(folder/"REPLAY.json")if(folder/"REPLAY.json").exists()else {}
    done=time.perf_counter_ns()
    result=dict(status="pass"if error is None and code==0 and close["method"]=="eof"else"fail",arm=arm,scene=scene,
        detail=detail,scientific_cache_dump=proofs,rows=rows,error=error,replay=replay,close=close,
        cost=dict(complete_sequence_ns=rows[-1]["timing"]["closed_ns"]-mark if rows else None,
            original_process_to_receipt_ns=rows[-1]["timing"]["process_to_receipt_ns"]if rows else None,
            full_lifecycle_ns=done-mark,parent_CPU_ns=time.process_time_ns()-cpu,
            child_CPU_s=final_times["CPU_s"],child_process_times=final_times,child_before_EOF=end_resources,
            rss_peak=max([end_resources.get("peak_working_set_bytes",0)]+[r["timing"]["after"].get("peak_working_set_bytes",0)for r in rows]),
            requested_client_ns=sum(r["timing"]["client_full_ns"]for r in rows if r["kind"]=="requested"),
            C_max_first_client_ns=sum(r["timing"]["client_full_ns"]for r in rows if r["C_uses_declared_max_first"])),
        total_kernel_calls=sum(r.get("work",{}).get("kernel_calls",0)for r in rows),
        total_operations={})
    for r in rows:
        for k,v in summarize_work(r.get("work",{}))["operations"].items():result["total_operations"][k]=result["total_operations"].get(k,0)+v
    result["receipt"]=save(folder/"SEQUENCE.json",result)
    return result

def validate_public(scenes,manifest):
    checks=[];used=[]
    for scene,details in scenes.items():
        for detail,variants in details.items():
            base=variants["A"];assert base["status"]=="pass"
            expected=sorted([r for r in base["rows"]if r["kind"]=="requested"],key=lambda r:r["logical_stage"])
            spec=manifest["scenes"][scene];names=spec["names"]
            for arm,seq in variants.items():
                assert seq["status"]=="pass",seq.get("error")
                actual=sorted([r for r in seq["rows"]if r["kind"]=="requested"],key=lambda r:r["logical_stage"])
                assert len(actual)==len(expected)==4
                for a,b in zip(expected,actual):
                    assert public(a["result"])==public(b["result"]),(scene,detail,arm,b["threshold_m"],"public")
                    assert b["result"]["execution_authority"]is False and b["result"]["coverage"]["total_pairs"]==spec["total_pairs"]
                    wa,wb=a["work"]["dispositions"],b["work"]["dispositions"]
                    key=lambda row:binary({k:row[k]for k in ("object_ids","status","reason","lower_bound_m")if k in row})
                    assert [key(x)for x in wa]==[key(x)for x in wb],(scene,detail,arm,"dispositions")
                    if arm=="D":
                        for pair,info in b["work"].get("pairs",{}).items():
                            if info.get("surface_lower_bound_cache_hit"):
                                ids=json.loads(pair)
                                lower=info.get("surface_lower_bound_key")or info.get("surface_lower_bound_sq_key")or info.get("negative_lower_sq_key")
                                assert lower is not None,("lower key missing",info)
                                used.append(dict(scene=scene,pair=[names[x]for x in ids],pair_ids=ids,lower_key=lower,
                                    threshold_m=b["threshold_m"],detail=detail,sequence=seq["receipt"],diagnostic=info))
                checks.append(dict(scene=scene,detail=detail,arm=arm,requested_stages=4,all_public_and_dispositions_equal=True))
    return checks,used

def cache_references(scenes):
    rows=[];missing=[]
    for scene,details in scenes.items():
        names=inputs.load(verify_files=False)["scenes"][scene]["names"]
        for detail,arms in details.items():
            for arm,seq in arms.items():
                dump=Path(seq["receipt"]["path"]).with_name("CACHE_PROOFS.json")
                measurements=read(dump).get("measurements",{})if dump.exists()else {}
                for row in seq["rows"]:
                    for pair,info in row.get("work",{}).get("pairs",{}).items():
                        ids=json.loads(pair);key=info.get("surface_dependency_key");value=measurements.get(key)
                        identity=dict(scene=scene,detail=detail,arm=arm,threshold_m=row["threshold_m"],pair=[names[x]for x in ids],
                            pair_ids=ids,cache_key=key,cache_dump=artifact(dump)if dump.exists()else None)
                        if value is not None:
                            rows.append(dict(**identity,measurement=value,canonical_native_indices_available=bool(value.get("witness_triangle_indices")or value.get("exact_witness_triangles"))))
                        else:missing.append(identity)
    return dict(kind="read_only_regular_product_measurement_cache_values_after_scientific_sequence",
        rows=rows,not_present_in_final_cache=missing,
        source_index_scope="retain original cached exact rank and points; optional canonical indices only when original regular product value contains them; no injected retain-witness computation")

def canonical_validation(scenes,manifest):
    legacy=load_module("_canonical033_frozen027",HERE.parent/"m6_bounded_surface_scan_027/inputs.py")
    original=legacy.load(verify_files=False)
    history=json.loads(Path(original["frames"]["BASE"]["truth"]["path"]).read_bytes())
    historical={tuple(sorted((x["object_a"],x["object_b"]))):x for x in history["pairs"]}
    checks=[]
    for scene,details in scenes.items():
        names=manifest["scenes"][scene]["names"]
        for detail,arms in details.items():
            indices={}
            for arm,seq in arms.items():
                mapping={}
                for row in seq["replay"].get("profile_inclusive",{}).get("canonical_triangle_rows",[]):
                    key=tuple(row["pair_ids"]);value=tuple(row["native_rows"])
                    if key in mapping:assert mapping[key]==value,(scene,arm,key,"same-source canonical changed")
                    mapping[key]=value
                indices[arm]=mapping
            for arm,seq in arms.items():
                covered=set();published=0
                for request_row in seq["rows"]:
                    for match in legacy.recover_matches(request_row["result"]):
                        key=tuple(o["id"]for o in match["objects"]);published+=1
                        assert key in indices["A"]and key in indices[arm],(scene,detail,arm,key,"positive canonical missing")
                        assert indices["A"][key]==indices[arm][key],(scene,detail,arm,key,"canonical differs from A")
                        covered.add(key)
                overlap=set(indices["A"])&set(indices[arm])
                assert overlap
                assert all(indices["A"][key]==indices[arm][key]for key in overlap),(scene,detail,arm,"overlap canonical differs")
                history_checked=0
                if scene=="base027":
                    for key in covered:
                        ordered_names=tuple(names[x]for x in key);reference=historical[tuple(sorted(ordered_names))]
                        witness=reference["witness"]
                        expected=(witness["triangle_a"],witness["triangle_b"])
                        if ordered_names!=(reference["object_a"],reference["object_b"]):expected=expected[::-1]
                        assert indices[arm][key]==expected,("old027 native witness",arm,ordered_names,indices[arm][key],expected)
                        history_checked+=1
                checks.append(dict(scene=scene,detail=detail,arm=arm,published_match_rows=published,
                    unique_positive_native_pairs=len(covered),canonical_overlap_with_A=len(overlap),
                    all_positive_canonical_equal_A=True,old027_reference_pairs=history_checked,
                    source="science-only scratch native-row observer; no optional evidence or added geometry Work"))
    return checks

def costs(variants):
    return {arm:sum(variants[detail][arm]["cost"]["complete_sequence_ns"]for detail in ("brief","full"))for arm in ARMS}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("action",choices=("science","measure"));p.add_argument("tag")
    p.add_argument("--freeze",type=Path,required=True);p.add_argument("--gate",type=Path);p.add_argument("--scenes",nargs="+")
    a=p.parse_args();assert a.tag and all(c.isalnum()or c in "_-"for c in a.tag)
    freeze_ref=artifact(a.freeze);frozen=read(a.freeze);assert frozen.get("status")in ("pass","PASS","frozen","ready")
    verify_freeze(frozen)
    manifest=inputs.load();out=PRIVATE/"runs"/a.tag;out.mkdir(parents=True,exist_ok=False)
    source={n:artifact(HERE/n)for n in ("inputs.py","runtime_entry.py","driver.py","inputs.json")}
    runtime_sources={arm:{n:artifact(PRIVATE/"runtime"/("B"if arm=="C"else arm)/"repo/human_eye_plugin"/n)
        for n in ("surface_proximity.py","scene_cache.py","task_query.py","surface_scan.py","blender_host.py")}for arm in ARMS}
    plan=save(out/"PLAN.json",dict(cycle_id="M6-SCAN-LOWER-BOUND-033",action=a.action,sources=source,runtime_sources=runtime_sources,
        freeze=freeze_ref,inputs=artifact(inputs.DEFAULT),orders=ORDERS,thresholds=TAUS,details=["brief","full"],
        science_proofs_only=a.action=="science",timing_basis="sum complete process-to-final-reply across independent brief/full sequences; C executes4,2,1,3 once each and reorders paid4mm body to logical final stage; lifecycle separate"))
    selected=a.scenes or manifest["primary_scenes"]
    assert all(s in manifest["scenes"]for s in selected)
    report=dict(status="fail",plan=plan,scenes={},waves=[],Blender=0,models=0)
    try:
        if a.action=="science":
            scenes={}
            for scene in selected:
                scenes[scene]={detail:{arm:sequence(arm,out/scene/detail/arm,scene,detail,manifest,proofs=True)for arm in ARMS}for detail in ("brief","full")}
            checks,used=validate_public(scenes,manifest)
            cache_ref=save(out/"MEASURED_CACHE_REFERENCES.json",cache_references(scenes))
            used_ref=save(out/"USED_CERTIFICATES.json",dict(status="pass",kind="post_timing_used_strong_lower_keys",rows=used,
                mesh_files={s:manifest["scenes"][s]["mesh_file"]for s in selected},A_sequences={s:{d:scenes[s][d]["A"]["receipt"]for d in ("brief","full")}for s in selected}))
            report.update(scenes={s:{d:{arm:x["receipt"]for arm,x in variants.items()}for d,variants in ds.items()}for s,ds in scenes.items()},checks=checks,used_certificates=used_ref,measured_cache_references=cache_ref)
            canonical=canonical_validation(scenes,manifest)
            report.update(status="pass",canonical_checks=canonical)
        else:
            assert a.gate is not None
            gate=read(a.gate);assert gate["status"]in ("pass","PASS","passed")
            assert gate["source_freeze"]==freeze_ref
            report["scientific_gate"]=artifact(a.gate)
            for scene in selected:
                scene_waves=[]
                for wave,order in enumerate(ORDERS,1):
                    variants={d:{}for d in ("brief","full")}
                    for arm in order:
                        for detail in ("brief","full"):
                            variants[detail][arm]=sequence(arm,out/scene/f"wave_{wave:02d}"/detail/arm,scene,detail,manifest)
                    validate_public({scene:variants},manifest)
                    c=costs(variants)
                    row=dict(scene=scene,wave=wave,order=order,complete_ns=c,
                        lifecycle_ns={arm:sum(variants[d][arm]["cost"]["full_lifecycle_ns"]for d in ("brief","full"))for arm in ARMS},
                        sequences={d:{arm:x["receipt"]for arm,x in v.items()}for d,v in variants.items()})
                    save(out/scene/f"wave_{wave:02d}"/"WAVE.json",row);scene_waves.append(row);report["waves"].append(row)
                stats={}
                for other in ("A","B","C"):
                    gains=[1-r["complete_ns"]["D"]/r["complete_ns"][other]for r in scene_waves]
                    stats["D_vs_"+other]=dict(paired_median_gain=median(gains),faster=sum(g>0 for g in gains),gains=gains)
                joint=sum(r["complete_ns"]["D"]<r["complete_ns"]["A"]and r["complete_ns"]["D"]<r["complete_ns"]["B"]for r in scene_waves)
                report["scenes"][scene]=dict(metrics=stats,jointly_faster_than_A_and_B=joint,
                    qualified_vs_A_and_B=joint>=5 and all(stats["D_vs_"+x]["paired_median_gain"]>0 for x in ("A","B")))
            report["status"]="pass"
        for ref in source.values():verify(ref)
        for arm in runtime_sources.values():
            for ref in arm.values():verify(ref)
        verify_freeze(frozen)
    except Exception:report["traceback"]=traceback.format_exc()
    save(out/"RESULTS.json",report);print(json.dumps(dict(status=report["status"],receipt=artifact(out/"RESULTS.json"))),flush=True)
    return int(report["status"]!="pass")

if __name__=="__main__":raise SystemExit(main())
