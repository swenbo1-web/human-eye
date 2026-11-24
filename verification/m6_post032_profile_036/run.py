"""One private ordinary GUI sequence per frozen workload using the installed b32g launcher."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import traceback

import numpy as np

HERE=Path(__file__).resolve().parent
RAW=Path("D:/HumanEye/runs/M6-036-POST032-PROFILE")
CYCLE="M6-036-POST032-PROFILE"
SOURCE="0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241"
FIXED=Path("D:/he_m3_bvh032_private_654c1f69")
ROOT=FIXED/".human-eye/releases/9.7.2+b32g"
PYTHON=FIXED/"venv/Scripts/python.exe"
LAUNCHER=ROOT/"admin/target_runtime_entry.py"
RELEASE=Path("D:/he_b32g_release_acceptance/matrix")
YB=Path("D:/he_m1_m2_source_region_scoped_measurement_001/slots/YB")
PRIOR=HERE.parent/"m6_same_frame_scoped_batch_034"
now=time.perf_counter_ns


def module(label,path):
    spec=importlib.util.spec_from_file_location(label,path)
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


transport=module("_m6_036_ordinary_stdio",HERE.parent/"m6_bounded_surface_scan_027"/"driver.py")
old=module("_m6_036_fixed_yanyite",PRIOR/"inputs.py")
frozen=module("_m6_036_frozen_inputs",HERE/"inputs.py")
save,read,pin=old.save,old.read,old.pin


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def binary(var):
    if type(var) is float:return {"binary64":var.hex()}
    if isinstance(var,list):return [binary(x) for x in var]
    if isinstance(var,dict):return {k:binary(x) for k,x in var.items()}
    return var


def hash_array(value,dtype):
    import hashlib
    return hashlib.sha256(np.asarray(value,dtype=dtype).tobytes(order="C")).hexdigest()


def fixture(name):
    if name=="Yanyite":
        base=read(PRIOR/"private/inputs/FROZEN.json")
        asset=pin(YB/"native/input.blend")
        assert asset["sha256"]==base["asset"]["sha256"]
        terminal=pin(YB/"initial_capture/TERMINAL_SOURCE.json")
        doc=read(terminal["path"])
        assert doc["source"]["frame"]==1 and doc["source"]["subframe"]==0.0
        expected={}
        for row in doc["objects"]:
            source=row["evaluated"]
            baseline=base["objects"][row["name"]]
            expected[row["name"]]={"world_sha256":hash_array(source["vertices_world_m"],"<f8"),
                                    "triangles_sha256":hash_array(source["triangles"],"<i4"),
                                    "matrix":row["matrix_world"],"visible":row["visible_get"]}
            assert expected[row["name"]]["world_sha256"]==baseline["evaluated_world_f64_le_sha256"]
            assert expected[row["name"]]["triangles_sha256"]==baseline["native_faces_i32_le_sha256"]
            assert binary(expected[row["name"]]["matrix"])==binary(baseline["matrix_world"])
            assert expected[row["name"]]["visible"]==baseline["visible_get"]
        high,low=base["requests_A"]
        return {"asset":asset,"terminal":terminal,"expected":expected,"sequence":[("high",high),("same_box",high),("low",low)],
                "oracle":base,"source_kind":"exact YB bytes re-bound from absent old B1 location",
                "frame":1,"subframe":0.0,"scale":doc["source"]["scale_length"]}
    f=RELEASE/("B_D48" if name=="D48" else "B_G60_D12")
    manifest=read(RELEASE/"FROZEN.json")
    asset=pin(f/"native/input.blend")
    assert asset["sha256"]==manifest["input_sha256"]["fixtures/"+("D48" if name=="D48" else "G60_D12")+".blend"]
    native=pin(f/"INITIAL.json")
    da=read(native["path"])
    fixed=frozen.case("D48" if name=="D48" else "G60_D12")
    expected={}
    archive_world_rounding={}
    for row in da["objects"]:
        local=np.asarray(row["vertices_local"],dtype=np.float64)
        matrix=np.asarray(row["matrix_world"],dtype=np.float64)
        world=(((local[:,0,None]*matrix[None,:3,0]+local[:,1,None]*matrix[None,:3,1])
                +local[:,2,None]*matrix[None,:3,2])+matrix[None,:3,3])*da["unit_scale_m"]
        archived=np.asarray(row["vertices_world"],dtype=np.float64)
        if hash_array(world,"<f8")!=hash_array(archived,"<f8"):
            delta=np.abs(world-archived)
            assert np.max(delta)<=np.spacing(np.max(np.abs(archived)))
            archive_world_rounding[row["name"]]={"coordinates":int(np.count_nonzero(delta)),
                                                "max_absolute_m":float(np.max(delta))}
        expected[row["name"]]={"local_sha256":hash_array(local,"<f8"),"world_sha256":hash_array(world,"<f8"),
             "triangles_sha256":hash_array(row["triangles"],"<i4"),"matrix":row["matrix_world"]}
    request=pin(f/"mcp/05_observe_0_REQUEST.json")
    answer=pin(f/"mcp/05_observe_0_RESPONSE.json")
    ask=read(request["path"])["params"]
    historical=json.loads(read(answer["path"])["result"]["content"][0]["text"])
    score=pin(f/"SCORE_0.json")
    assert read(score["path"])["score"]["task_success"]
    return {"asset":asset,"terminal":native,"expected":expected,"sequence":[("cold",ask),("warm",ask)],
            "prior_request":request,"prior_response":answer,"prior_score":score,"oracle":historical,
            "source_kind":"same file SHA as frozen product Git fixture, real ordinary world mesh validated independently",
            "frame":fixed["frame"],"subframe":fixed["subframe"],"scale":da["unit_scale_m"],
            "archive_world_rounding":archive_world_rounding}


class Client(transport.Client):
    def __init__(self,folder,owner,name,install=None):
        self.folder=folder
        folder.mkdir(exist_ok=False)
        self.audit=folder/"AUDIT.jsonl"
        self.config=folder/"CONFIG.json"
        self.source=install["source_sha256"] if install else SOURCE
        self.version=install["version"] if install else "9.7.2+b32g"
        self.role=install["role"] if install else "research_baseline"
        package=install["site_packages"] if install else str(ROOT/"site-packages")
        prefix=install["command_prefix"] if install else [str(PYTHON),"-I","-B",str(LAUNCHER)]
        save(self.config,{"schema_version":"1.0","enabled":True,"observe_on_prompt":False,
            "project_root":package,"state_file":str(folder/"STATE.json"),
            "audit_file":str(self.audit),"quad_size":128,"max_sessions":4,"request_budget_s":30.0,
            "expected_identity":{"source_sha256":self.source},
            "blender":{"host":owner.host,"port":owner.port,"timeout_s":30.0}})
        args=[*prefix,"serve","--config",str(self.config)]
        if name=="Yanyite":args.append("--source-region-measurement")
        env={key:value for key,value in os.environ.items() if not key.upper().startswith(("HUMAN_EYE_","PYTHON"))}
        env.update({k:"1" for k in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS")})
        self.stderr=(folder/"STDIO.stderr").open("xb")
        self.seq,self.wire,self.responses=0,[],queue.Queue()
        self.started=now()
        self.worker=subprocess.Popen(args,cwd=folder,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                    stderr=self.stderr,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        save(folder/"LAUNCH.json",{"command":args,"python":pin(Path(prefix[0])),"entry":pin(Path(prefix[-1])),
                                    "config":pin(self.config),"popen_pid":self.worker.pid,
                                    "identity_role":self.role,"source_instrumentation":install is not None})
        self.reader=threading.Thread(target=self.receive,daemon=True)
        self.reader.start()

    def open(self,name):
        hello,timing=self.call("initialize",{"protocolVersion":"2025-03-26","capabilities":{},
                              "clientInfo":{"name":CYCLE,"version":"1"}})
        ident=hello["result"]["_meta"]["human_eye"]
        assert ident["source_sha256"]==self.source and ident["source_file_count"]==143 and ident["distribution_version"]==self.version and ident["production_mode"] is True
        self.call("notifications/initialized",notify=True)
        catalog, tools_time=self.call("tools/list")
        tool,=[t for t in catalog["result"]["tools"] if t["name"]=="human_eye_scene_observe"]
        announced="source_region_measurement" in json.dumps(tool,ensure_ascii=False)
        assert announced if name=="Yanyite" else not announced
        # Startup event comes from the actual interpreter, which may be a child of the venv redirector.
        event,=[row for row in lines(self.audit) if row.get("measurement_scope")=="service_constructor_only"]
        self.server_pid=event["pid"]
        assert event["runtime_identity"]["build_id"]=="sha256:"+self.source
        assert event["identity_check"]["compatible"] and event["identity_check"]["actual"]["source_sha256"]==self.source
        save(self.folder/"STARTUP.json",{"hello":hello,"timing":timing,"catalog":catalog,"tools_time":tools_time,
            "actual_pid":self.server_pid,"startup_trace":event,"scoped_mode_advertised":announced})


def snapshot(host,data,folder,label):
    mark=now()
    snap=host.run((HERE/"snapshot.py").read_text(encoding="utf8"),timeout_s=30)
    save(folder/(label+"_RPC.json"),snap)
    reply=snap["response"]
    assert reply["status"]=="success"
    prefix="M6_036_SNAPSHOT:"
    line,=[line for line in reply["result"]["result"].splitlines() if line.startswith(prefix)]
    answer=json.loads(line.removeprefix(prefix))
    assert answer["pid"]==host.pid and not answer["background"] and answer["main_thread"]
    assert pin(answer["asset"])["sha256"]==data["asset"]["sha256"]
    assert Path(answer["asset"]).resolve().is_relative_to(host.workspace.resolve())
    assert answer["scale"]==data["scale"]
    if data["frame"] is not None:
        assert answer["frame"]==data["frame"] and answer["subframe"]==data["subframe"]
    assert {n for n,o in answer["geometry"].items() if o["type"]=="MESH"}==set(data["expected"])
    for name,checks in data["expected"].items():
        for key,value in checks.items():
            assert binary(answer["geometry"][name][key])==binary(value),(name,key)
    save(folder/(label+".json"),answer)
    return answer,now()-mark


def verify_answers(name, data, rows, before, source=SOURCE):
    reference=data["oracle"]
    for row in rows:
        assert not row["tool_error"] and not row["rpc_error"],row["result"]
        b=row["result"]
        if name=="Yanyite":
            assert b["status"]=="complete" and b["read_only"] is True and b["unit"]=="m"
            claim=reference["regions"]["high" if row["step"]!="low" else "low"]
            for field,value in (("world_box_m",claim["box_m"]),("selected_triangle_count",claim["triangle_count"]),
                ("distance_m",claim["distance_m"]),("point_a_m",claim["source_point_world_m"]),
                ("point_b_m",claim["reference_point_world_m"]),("direction_a_to_b",[0.,0.,1.]),
                ("source_triangle_a",min(claim["source_witness_triangle_ids"])),
                ("source_triangle_b",min(claim["cube_witness_triangle_ids"]))):
                assert binary(b[field])==binary(value),(field,b[field],value)
            assert b["source_triangle_index_domain"]=="zero_based_object_local_current_evaluated_capture_triangle_rows"
            for role,label in (("region_object","target"),("reference_object","reference")):
                exp=reference[label]
                assert b[role]["name"]==exp and b[role]["instance_id"]==before["geometry"][exp]["instance"]
        elif name=="D48":
            assert b["status"]=="complete" and b["result_kind"]=="surface_nearest"
            assert [o["name"] for o in b["nearest_objects"]]==["Peer_000"]
            assert binary(b["coverage"])==binary(reference["coverage"])
            assert binary(b["distance_m"])==binary(reference["distance_m"])
            def facts(x):
                return [{k:v for k,v in row.items() if k!="candidate"} for row in x["best_known_evidence"]]
            assert binary(facts(b))==binary(facts(reference))
        else:
            assert b["status"]=="observed" and b["result_kind"]=="task_query"
            assert len(b["pairs"])==1
            assert binary(b["pairs"][0]["facts"])==binary(reference["pairs"][0]["facts"])
            assert b["pairs"][0]["facts"]["closed_solid_relation"]["value"]=="separated"
        if name!="Yanyite":
            assert b["binding"]["runtime_source_sha256"]==source and not b["execution_authority"]


def union_ns(spans):
    merged=[]
    for lo,hi in sorted(spans):
        if merged and lo<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(merged[-1][1],hi))
        else:
            merged.append((lo,hi))
    return sum(hi-lo for lo,hi in merged)


def account(trace):
    spans=trace["spans"]
    def interval(s):
        begin=s["start_offset_ns"]
        return begin,begin+s["duration_ns"]
    out=[]
    for s in spans:
        lo,hi=interval(s)
        children=[child for child in spans if child["parent_span_id"]==s["span_id"]]
        known=[]
        for child in children:
            a,b=interval(child)
            if child["thread_id"]==s["thread_id"] and lo<=a<=b<=hi:
                known.append((a,b))
        out.append({"id":s["span_id"],"name":s["name"],"parent":s["parent_span_id"],
            "inclusive_ns":s["duration_ns"],"exclusive_ns":s["duration_ns"]-union_ns(known),
            "unsubtracted_children":len(children)-len(known),"thread":s["thread_id"]})
    root_thread=trace["thread_id"]
    included=[interval(s) for s in spans if s["thread_id"]==root_thread]
    tail=max([hi for _,hi in included]+[trace["duration_ns"]])
    root_union=union_ns(included)
    return {"spans":out,"same_thread_measured_union_ns":root_union,
            "trace_unclassified_ns":tail-root_union,
            "recorded_trace_time_ns":trace["duration_ns"],"interval_accounting_extent_ns":tail,
            "separate_client_and_product_clocks":True}


def associate(client,name,rows):
    return associate_raw(client.folder,client.audit,client.server_pid,name,rows,client.source)


def associate_raw(folder,audit_path,server_pid,name,rows,source=SOURCE):
    audit=lines(audit_path)
    assert all(row.get("event")!="request_trace" or row["trace"]["pid"]==server_pid for row in audit)
    for row in rows:
        mid=row["timing"]["id"]
        t,=[d for d in audit if d.get("event")=="request_trace" and str(d["trace"]["annotations"].get("mcp_request_id"))==mid]
        trace=t["trace"]
        assert trace["annotations"]["include_image"] is False
        if "trace_id" in row["result"]:
            assert row["result"]["trace_id"]==trace["trace_id"]
        assert t["pid"]==server_pid and t["runtime_identity"]["build_id"]=="sha256:"+source
        assert t["identity_check"]["compatible"] and t["identity_check"]["actual"]["source_sha256"]==source
        assert trace["annotations"]["mcp_native_image_block_count"]==0 and not trace["image_events"]
        assert trace["outcome"] in {"completed","complete","observed"} and trace["annotations"]["delivery"]=="stdio_write_completed"
        wanted={"D48":"observation.surface_nearest","G60":"observation.task_facts",
                "Yanyite":"host.capture_source_region_pair"}[name]
        assert any(s["name"]==wanted for s in trace["spans"])
        observed=[d for d in audit if d.get("event")=="observe" and d.get("request_id")==trace["request_id"]]
        row.update(telemetry=trace,analysis=account(trace),observe_records=observed,
                   request=pin(folder/(mid+".TX.bin")),response=pin(folder/(mid+".RX.bin")))
    if name in ("D48","G60"):
        a,b=[row["observe_records"][0]["task_work"] for row in rows]
        assert a["result_cache_hit"] is False and b["result_cache_hit"]
        assert (a["kernel_calls"]==47 and b["kernel_calls"]==0) if name=="D48" else (
            a["surface_pair_count"]==a["closed_solid_pair_count"]==1 and
            b["surface_pair_count"]==b["closed_solid_pair_count"]==0)


def slot(folder,name,host_api,support,window,install=None):
    folder.mkdir(parents=True)
    data=fixture(name)
    save(folder/"INPUT.json",{k:v for k,v in data.items() if k!="oracle"})
    errors,rows,closes=[],[],{}
    host=client=before=after=None
    start=now()
    clocks={}
    try:
        host=host_api.Owned(folder/"native",data["asset"],support,window)
        clocks["gui_ready_ns"]=now()-start
        before,clocks["QA_before_ns"]=snapshot(host,data,folder,"BEFORE")
        client=Client(folder/"client",host,name,install)
        mark=now()
        client.open(name)
        clocks["handshake_ns"]=now()-mark
        for label, ask in data["sequence"]:
            state={"host":transport.counters(host.pid),"product":transport.counters(client.server_pid)}
            row=client.observe(ask)
            response_end=now()
            row.update(step=label,counters_before=state,
                       counters_after={"host":transport.counters(host.pid),"product":transport.counters(client.server_pid)})
            row["timing"]["full_body_decoded_ns"]=response_end
            row["timing"]["business_ns"]=response_end-row["timing"]["started_ns"]
            rows.append(row)
            assert not row["tool_error"] and not row["rpc_error"],row["result"]
        clocks["cold_through_first_reply_ns"]=rows[0]["timing"]["full_body_decoded_ns"]-start
        clocks["business_sequence_elapsed_ns"]=rows[-1]["timing"]["full_body_decoded_ns"]-rows[0]["timing"]["started_ns"]
        after,clocks["QA_after_ns"]=snapshot(host,data,folder,"AFTER")
        assert binary({k:v for k,v in before.items() if k!="resident"})==binary({k:v for k,v in after.items() if k!="resident"})
        verify_answers(name,data,rows,before,client.source)
    except Exception:
        errors.append(traceback.format_exc())
    finally:
        for key, obj in (("product",client),("GUI",host)):
            if obj:
                mark=now()
                try:
                    result=obj.close()
                    assert result==0 if key=="product" else result["status"]=="pass"
                    closes[key]={"elapsed_ns":now()-mark,"receipt":result}
                except Exception:
                    errors.append(traceback.format_exc())
    clocks["full_lifecycle_ns"]=now()-start
    if not errors:
        try:
            associate(client,name,rows)
        except Exception:
            errors.append(traceback.format_exc())
    value={"cycle_id":CYCLE,"load":name,"status":"pass" if not errors else "fail","errors":errors,
           "identity_role":install["role"] if install else "research_baseline","rows":rows,"clocks":clocks,"closes":closes,
           "QA_unchanged":before is not None and after is not None and not errors}
    save(folder/"RESULT.json",value)
    return {"load":name,"status":value["status"],"receipt":pin(folder/"RESULT.json")}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("tag")
    p.add_argument("--window",type=Path,required=True)
    p.add_argument("--loads",nargs="+",choices=("D48","Yanyite","G60"),default=["D48","Yanyite","G60"])
    p.add_argument("--diagnostic",type=Path)
    args=p.parse_args()
    assert args.tag and Path(args.tag).name==args.tag
    window=read(args.window)
    assert window["status"]=="available" and window["cycle_id"]==CYCLE
    install=None
    if args.diagnostic:
        assert args.loads==["D48"]
        assert args.diagnostic.resolve()==(RAW/"diagnostic/DIAGNOSTIC_INSTALL.json").resolve()
        install=read(args.diagnostic)
        assert install["status"]=="pass" and install["role"]=="diagnostic" and install["source_count"]==143
        assert install["source_sha256"]!=SOURCE and install["baseline_installation_changed"] is False
        assert Path(install["command_prefix"][0]).resolve()==PYTHON.resolve()
    gui=module("_m6_036_normal_gui",HERE/"gui.py")
    support=gui.prepare()
    folder=RAW/"slots"/args.tag
    folder.mkdir(parents=True)
    save(folder/"RUN.json",{"window":pin(args.window),"launcher":pin(LAUNCHER),"python":pin(PYTHON),
        "sources":[pin(HERE/f) for f in ("run.py","snapshot.py","gui.py","gui_worker.py","TASK.md","INPUTS.json","inputs.py")],
        "support":support,"loads":args.loads,"source_sha256":install["source_sha256"] if install else SOURCE,
        "diagnostic_install":pin(args.diagnostic) if install else None,"no_wire_tap":True})
    t=now()
    rows=[]
    for name in args.loads:
        result=slot(folder/name,name,gui,support,window,install)
        rows.append(result)
        print(name,result["status"],flush=True)
    status="pass" if all(row["status"]=="pass" for row in rows) else "fail"
    save(folder/"RESULTS.json",{"cycle_id":CYCLE,"status":status,"rows":rows,"recording_wall_ns":now()-t})
    return int(status!="pass")


if __name__=="__main__":
    raise SystemExit(main())
