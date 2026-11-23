"""Freeze owned transport helpers and drive actual or explicitly replayed MCP requests."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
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

HERE=Path(__file__).resolve().parent
PRIVATE=HERE/"private"
ROOT=HERE.parents[1]
CYCLE="M6-BVH-ENTRY-QUALIFICATION-024"
RUNTIME_COMMIT="e800667077a6c390dbc1f49aa46ba9a01b153de5"
SOURCE_COMMIT="743a484f16f1dadff8dedcf1abad8d0a14398d17"
CONTRACT="e8703599ea976353302e7a2897fe3f4a305cbaaf"
PYTHON=Path("D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe")
BLENDER=Path("D:/Tools/blender5.2/blender.exe")
WARM=("AOT","OTA","TAO","ATO","TOA","OAT")
COLD=("ATO","TOA","OAT")
REQUEST_BUDGET=30.
SETUP=PRIVATE/"entry_support"
TOOL="human_eye_scene_observe"


def encode(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf8")


def read(path):
    return json.loads(Path(path).read_bytes())


def fresh(path,value):
    path=Path(path)
    with path.open("xb") as stream:
        stream.write(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False).encode("utf8")+b"\n")
    return artifact(path)


def artifact(path):
    path=Path(path).resolve(strict=True)
    with path.open("rb") as file:
        digest=hashlib.file_digest(file,"sha256").hexdigest()
    return dict(path=str(path),sha256=digest,bytes=path.stat().st_size)


def verify(ref):
    path=Path(ref["path"])
    current=artifact(path)
    if any(current[k]!=ref[k] for k in ("sha256","bytes")):
        raise ValueError("bound file changed: "+str(path))
    return path


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    loaded=importlib.util.module_from_spec(spec)
    sys.modules[name]=loaded
    spec.loader.exec_module(loaded)
    return loaded


def prepare():
    started=time.perf_counter()
    SETUP.mkdir(parents=True,exist_ok=False)
    paths={}
    for commit,relative in [(RUNTIME_COMMIT,"verification/m2_tight_directory_001/measurement/"+name)
        for name in ("owned_native.py","wire_meter.py")]+[(SOURCE_COMMIT,"verification/m3_pair_scalability_001/entry/qa_snapshot.py")]:
        reference=commit+":"+relative
        expected=subprocess.check_output(["git","rev-parse",reference],cwd=ROOT,text=True).strip()
        content=subprocess.check_output(["git","cat-file","blob",expected],cwd=ROOT)
        if hashlib.sha1(b"blob "+str(len(content)).encode()+b"\0"+content).hexdigest()!=expected:
            raise ValueError("transport helper Git object checksum mismatch")
        path=SETUP/Path(relative).name
        with path.open("xb") as out:
            out.write(content)
        paths[path.name]=dict(artifact(path),blob=expected,source=reference)
    proc=subprocess.run([str(PYTHON),"-I","-B","-X","utf8","-c",
        "import sys,numpy,PIL; print(sys.version); print(numpy.__version__); print(PIL.__version__)"],
        capture_output=True,check=True)
    print(fresh(SETUP/"PLAN.json",dict(cycle_id=CYCLE,contract=CONTRACT,helpers=paths,python=artifact(PYTHON),
        blender=artifact(BLENDER),dependency_versions=proc.stdout.decode().splitlines(),
        warm_order=WARM,cold_order=COLD,original_budget_s=REQUEST_BUDGET,
        warm_definition="fresh product process per arm/wave; initialize, tools/list and live directory primer, then first request per case; no direct cache resets",
        natural_repeat="one separate immediate cache-control repeat, after wave one target measurements",
        cold_definition="fresh product process and host link from pre-spawn through first complete business receipt; exclusive Blender scene startup measured separately",
        diagnostic_definition="shared kernel instrumentation in separate transport passes; detailed instrumentation is outside measured main pairings",
        setup_wall_s=time.perf_counter()-started)))


class WinCounters(ctypes.Structure):
    _fields_=[("cb",wintypes.DWORD),("faults",wintypes.DWORD)]+[(k,ctypes.c_size_t) for k in (
        "peak","resident","qp","q","nqp","nq","page","peak_page")]


def counters(pid):
    if os.name!="nt":
        return {}
    win=ctypes.WinDLL("kernel32",use_last_error=True)
    win.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
    win.OpenProcess.restype=wintypes.HANDLE
    win.CloseHandle.argtypes=(wintypes.HANDLE,)
    win.GetProcessTimes.argtypes=(wintypes.HANDLE,*[ctypes.POINTER(wintypes.FILETIME)]*4)
    ps=ctypes.WinDLL("psapi",use_last_error=True)
    ps.GetProcessMemoryInfo.argtypes=(wintypes.HANDLE,ctypes.POINTER(WinCounters),wintypes.DWORD)
    handle=win.OpenProcess(0x1000|0x10,False,pid)
    if not handle:
        return dict(unavailable=ctypes.get_last_error())
    try:
        mem=WinCounters()
        mem.cb=ctypes.sizeof(mem)
        times=[wintypes.FILETIME() for _ in range(4)]
        if not ps.GetProcessMemoryInfo(handle,ctypes.byref(mem),mem.cb) or not win.GetProcessTimes(
            handle,*map(ctypes.byref,times)):
            return dict(unavailable=ctypes.get_last_error())
        cpu=sum((t.dwHighDateTime<<32)+t.dwLowDateTime for t in times[2:])/1e7
        return dict(cpu_s=cpu,peak_working_set_bytes=mem.peak,current_working_set_bytes=mem.resident)
    finally:
        win.CloseHandle(handle)


def runtime_path(arm,instrumented=False):
    variant="instrumented" if instrumented else "runtime"
    return (PRIVATE/variant/arm/"repo").resolve(strict=True)


def events(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line] if path.exists() else []


class Product:
    def __init__(self,folder,arm,native,*,instrumented=False,replay=None):
        self.folder=folder
        self.folder.mkdir(parents=True,exist_ok=False)
        self.arm=arm
        self.native=native
        self.runtime=runtime_path(arm,instrumented)
        self.audit=folder/"AUDIT.jsonl"
        self.kernel=folder/"KERNEL.jsonl"
        self.config=folder/"CONFIG.json"
        host=native.host if native is not None else "127.0.0.1"
        port=native.port if native is not None else 9
        fresh(self.config,dict(schema_version="1.0",enabled=True,observe_on_prompt=False,
            project_root=str(self.runtime),state_file=str(folder/"STATE.json"),audit_file=str(self.audit),
            request_budget_s=REQUEST_BUDGET,blender=dict(host=host,port=port,timeout_s=REQUEST_BUDGET)))
        base_python=Path(sys._base_executable).resolve(strict=True)
        deps=Path(sys.prefix)/"Lib/site-packages"
        args=[str(base_python),"-I","-B","-X","utf8",str(HERE/"entry_server.py"),str(self.runtime),str(self.config),
            "--dependencies",str(deps)]
        env={k:v for k,v in os.environ.items() if not k.startswith("HUMAN_EYE_") and not k.startswith("PYTHON")}
        for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
            env[k]="1"
        if instrumented:
            args.extend(["--kernel-trace",str(self.kernel)])
            env["HUMAN_EYE_024_KERNEL_TRACE"]="1"
        if replay is not None:
            args.extend(["--replay-captures",str(replay)])
        self.seq=0
        self.responses=queue.Queue()
        self.raw=(folder/"STDIO.stdout").open("xb")
        self.err=(folder/"STDIO.stderr").open("xb")
        self.started=time.perf_counter_ns()
        self.proc=subprocess.Popen(args,cwd=self.runtime,env=env,stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=self.err,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.reader=threading.Thread(target=self._read,daemon=True)
        self.reader.start()

    def _read(self):
        with self.proc.stdout:
            for line in self.proc.stdout:
                self.raw.write(line)
                self.responses.put((time.perf_counter_ns(),line))
        self.responses.put((time.perf_counter_ns(),None))

    def call(self,method,params=None,*,notify=False):
        self.seq+=1
        req={"jsonrpc":"2.0","method":method}
        if params is not None:
            req["params"]=params
        key=f"{self.seq:03d}"
        if not notify:
            req["id"]=key
        buf=encode(req)+b"\n"
        (self.folder/(key+".TX.bin")).write_bytes(buf)
        before=counters(self.proc.pid)
        started=time.perf_counter_ns()
        self.proc.stdin.write(buf)
        self.proc.stdin.flush()
        if notify:
            return None
        try:
            wire_end,raw=self.responses.get(timeout=REQUEST_BUDGET+12.)
        except queue.Empty as exc:
            raise TimeoutError("client timed out past original request limit") from exc
        if raw is None:
            raise RuntimeError("product exited before complete stdio response: "+str(self.proc.poll()))
        wire=json.loads(raw)
        ended=time.perf_counter_ns()
        (self.folder/(key+".RX.bin")).write_bytes(raw)
        if wire.get("id")!=key:
            raise ValueError("mismatched MCP response id")
        after=counters(self.proc.pid)
        return wire,dict(id=key,wire_wait_ns=wire_end-started,client_decode_ns=ended-wire_end,
            client_full_ns=ended-started,process_to_receipt_ns=ended-self.started,
            timing_started_ns=started,timing_ended_ns=ended,tx_bytes=len(buf),rx_bytes=len(raw),
            peak_working_set_bytes=after.get("peak_working_set_bytes"),
            process_CPU_delta_s=(after["cpu_s"]-before["cpu_s"] if "cpu_s" in before and "cpu_s" in after else None),
            process_CPU_since_start_s=after.get("cpu_s"))

    def initialize(self):
        wire,info=self.call("initialize",dict(protocolVersion="2025-03-26",capabilities={},
            clientInfo={"name":"m6-bvh-entry-qualification-024","version":"1"}))
        loaded=read(self.config.with_name("LOADED.json"))
        ident=wire["result"]["_meta"]["human_eye"]
        if ident["source_sha256"]!=loaded["binding"]["source_sha256"] or loaded["pid"]!=self.proc.pid:
            raise ValueError("runtime handshake source mismatch")
        self.call("notifications/initialized",notify=True)
        tools,tool_info=self.call("tools/list")
        if TOOL not in [x["name"] for x in tools["result"]["tools"]]:
            raise ValueError("public observe not available")
        fresh(self.folder/"STARTUP.json",dict(initialize=info,identity=ident,tools=tool_info))

    def observe(self,query):
        cursor=len(events(self.audit))
        wire,timing=self.call("tools/call",dict(name=TOOL,arguments={"session_id":"024","include_image":False,"query":query}))
        result=wire.get("result",{})
        body=result.get("structuredContent")
        if not isinstance(body,dict):
            blocks=result.get("content",[])
            try:
                body=json.loads(blocks[0]["text"]) if blocks else None
            except (ValueError,KeyError,IndexError):
                body=None
        audit=events(self.audit)[cursor:]
        trace=[row for row in audit if (row.get("trace") or {}).get("annotations",{}).get("mcp_request_id")==timing["id"]]
        since=[row for row in audit if row.get("event") in ("observe","source_region_observed","observe_source_region")]
        scoped_work=since[-1].get("task_work") if since else None
        kernel=[row for row in events(self.kernel) if row["id"]==timing["id"]]
        out=dict(query=query,body=body,tool_error=bool(result.get("isError") or "error" in wire),
            rpc_error=wire.get("error"),trace=trace,latest_observe_work=scoped_work,kernel=kernel,timing=timing)
        fresh(self.folder/(timing["id"]+".OBSERVE.json"),out)
        return out

    def close(self):
        started=time.perf_counter_ns()
        mode="eof"
        try:
            self.proc.stdin.close()
        except (BrokenPipeError,OSError):
            mode="pipe_already_closed"
        try:
            code=self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            code=self.proc.wait(timeout=10)
            mode="terminate_after_client_close_timeout"
        self.reader.join(timeout=2)
        self.raw.close()
        self.err.close()
        return fresh(self.folder/"CLOSE.json",dict(pid=self.proc.pid,exit_code=code,close=mode,
            sequenced_messages=self.seq,wall_ns=time.perf_counter_ns()-started,source=artifact(self.runtime/"human_eye_plugin/surface_proximity.py")))


def surface_work(row):
    def walk(obj):
        if isinstance(obj,dict):
            if "narrow_phase_pairs" in obj and "node_pair_visits" in obj:
                yield obj
            else:
                for entry in obj.values():
                    yield from walk(entry)
        elif isinstance(obj,list):
            for entry in obj:
                yield from walk(entry)
    return next(walk(row["latest_observe_work"]),None) or next(walk(row["trace"]),None) or next(walk(row["kernel"]),None)


def fact_from(body):
    if not isinstance(body,dict):
        return None
    facts=body.get("facts",{})
    if "surface_proximity" in facts:
        return facts["surface_proximity"]
    # The normal source-region evidence projection can place the fact deeper.
    for key,node in body.items():
        if key=="surface_proximity" and isinstance(node,dict):
            return node
        if isinstance(node,dict) and key not in ("binding","runtime_identity"):
            found=fact_from(node)
            if found is not None:
                return found
    return None


def classify(row):
    work=surface_work(row)
    fact=fact_from(row["body"])
    path="dual_tree" if work and work.get("node_pair_visits",0)>0 else (
        "linear_or_zero" if work and work.get("narrow_phase_pairs",0)>0 else "no_kernel_evidence")
    return dict(valid=not row["tool_error"] and isinstance(fact,dict) and fact.get("status")=="measured",
        path=path,fact=fact,work=work,request_wall_s=row["timing"]["client_full_ns"]/1e9,
        entry_wall_s=row["timing"]["process_to_receipt_ns"]/1e9,request_id=row["timing"]["id"])


def native_start(scene,folder):
    plan=read(SETUP/"PLAN.json")
    for ref in plan["helpers"].values():
        verify(ref)
    helper=module("native_024",SETUP/"owned_native.py")
    source=verify(scene["blend"])
    started=time.perf_counter_ns()
    native=helper.NativeSession.start(blender=str(BLENDER),asset=source,workspace=folder,
        deadline_ns=started+590*10**9,condition="N",expected_asset_sha256=scene["blend"]["sha256"],max_calls=128)
    return native, (time.perf_counter_ns()-started)/1e9





def query(case):
    return case.get("query") or dict(mode="task",objects=[{"name":label} for label in case["pair"]],
        requested_facts=["surface_proximity"])


def case_result(peer,case):
    try:
        host_before=counters(peer.native.process.pid) if peer.native is not None else {}
        row=peer.observe(query(case))
        host_after=counters(peer.native.process.pid) if peer.native is not None else {}
        result=classify(row)
        result["receipt"]=artifact(peer.folder/(row["timing"]["id"]+".OBSERVE.json"))
        result["product_process"]=row["timing"]
        result["Blender_process_cpu_delta_s"]=(host_after["cpu_s"]-host_before["cpu_s"]
            if "cpu_s" in host_before and "cpu_s" in host_after else None)
        result["Blender_process_peak_working_set_bytes"]=host_after.get("peak_working_set_bytes")
        body=row["body"]
        result["binding"]=None if body is None else body.get("binding")
        return result
    except Exception as exc:
        reference=fresh(peer.folder/("FAILED_"+str(peer.seq)+".json"),
            dict(exception=repr(exc),traceback=traceback.format_exc(),case=case["id"]))
        return dict(valid=False,path="transport_or_client_failure",error=repr(exc),receipt=reference)


def assert_snapshot(scene,native,folder):
    path=SETUP/"qa_snapshot.py"
    out=native.run(path.read_text(encoding="utf8"),timeout_s=30)
    fresh(folder/"QA_SNAPSHOT_RECEIPT.json",out)
    result=out["response"]
    if result["status"]!="success":
        raise RuntimeError("owned Blender readback failed")
    actual=json.loads(result["result"]["result"])
    fresh(folder/"REOPENED_SNAPSHOT.json",actual)
    bound={r["name"]:r for r in actual["objects"]}
    expected={r["name"]:r for r in scene["objects"]}
    if set(expected)-set(bound):
        raise RuntimeError("frozen Blender object names missing on independent reopen")
    source=module("inputs_compare_024",HERE/"inputs.py")
    frozen={r["name"]:r for r in source.scene_objects(scene)}
    checked={}
    for name,wanted in expected.items():
        row=bound[name]
        pair=[len(row["vertices_world"]),len(row["triangles"])]
        declared=[wanted.get("vertex_count"),wanted.get("triangle_count")]
        if all(x is not None for x in declared) and pair!=declared:
            raise RuntimeError("frozen Blender topology changed for "+name)
        if wanted.get("object_id") and wanted["object_id"]!=row["object_id"]:
            raise RuntimeError("frozen Blender object identity changed for "+name)
        if any(row[key]!=frozen[name][key] for key in ("vertices_local","matrix_world","triangles")):
            raise RuntimeError("independent Blender geometry bytes differ for "+name)
        checked[name]=dict(counts=pair,object_id=row["object_id"],archived_native_arrays_equal=True,geometry_sha256=hashlib.sha256(
            encode([row["vertices_local"],row["matrix_world"],row["triangles"]])).hexdigest())
    return fresh(folder/"REOPEN_BINDING.json",dict(scene=scene["id"],objects=checked,source_scene=scene["blend"]))


def request_driver(root,scene,native,mode,instrumented=False,replay=None):
    cases=scene["cases"]
    rows=[]
    if mode=="preflight":
        peer=Product(root/"A", "A",native)
        try:
            peer.initialize()
            case=next(v for v in cases if set(v["pair"])=={"Target","Competing_001"})
            verdict=case_result(peer,case)
            return dict(arm="A",case=case["id"],**verdict)
        finally:
            peer.close()
    if mode=="warm":
        for rep,order in enumerate(WARM,1):
            peers={}
            try:
                for arm in order:
                    peer=Product(root/f"warm_{rep}_{arm}",arm,native)
                    peers[arm]=peer
                    peer.initialize()
                    peer.observe({"mode":"directory"})
                for case in cases:
                    for arm in order:
                        record=case_result(peers[arm],case)
                        rows.append(dict(repeat=rep,order=order,arm=arm,case=case["id"],kind="warm",**record))
                if rep==1:
                    for case in cases:
                        for arm in order:
                            record=case_result(peers[arm],case)
                            rows.append(dict(repeat=rep,order=order,arm=arm,case=case["id"],kind="natural_repeat",**record))
            finally:
                for peer in peers.values():
                    peer.close()
            fresh(root/f"WARM_{rep:02}.json",rows[-len(cases)*3*(2 if rep==1 else 1):])
            print(scene["id"],"warm",rep,flush=True)
    elif mode=="cold":
        for rep,order in enumerate(COLD,1):
            start=len(rows)
            for case in cases:
                for arm in order:
                    cell=root/f"cold_{rep}_{case['id']}_{arm}"
                    cell.mkdir()
                    beginning=time.perf_counter_ns()
                    worker=peer=None
                    host_started=None
                    host_closed=None
                    try:
                        worker,host_started=native_start(scene,cell/"native")
                        peer=Product(cell/"product",arm,worker)
                        peer.initialize()
                        record=case_result(peer,case)
                        if "product_process" in record:
                            record["host_and_client_cold_wall_s"]=(record["product_process"]["timing_ended_ns"]-beginning)/1e9
                    except Exception as error:
                        record=dict(valid=False,path="cold_setup_failure",error=repr(error),
                            failed_wall_s=(time.perf_counter_ns()-beginning)/1e9)
                        fresh(cell/"FAILURE.json",dict(record,traceback=traceback.format_exc()))
                    finally:
                        if peer is not None:
                            peer.close()
                        if worker is not None:
                            host_closed=worker.close()
                    rows.append(dict(repeat=rep,order=order,arm=arm,case=case["id"],kind="cold",
                        Blender_start_wall_s=host_started,Blender_close=host_closed,**record))
            fresh(root/f"COLD_{rep:02}.json",rows[start:])
            print(scene["id"],"cold",rep,flush=True)
    elif mode in ("diagnostic","replay"):
        for arm in "AOT":
            peer=Product(root/arm,arm,native,instrumented=True,replay=replay)
            try:
                peer.initialize()
                for case in cases:
                    record=case_result(peer,case)
                    rows.append(dict(arm=arm,case=case["id"],kind=mode,**record))
            finally:
                peer.close()
    return rows


def go(mode,tag,inputs_path,scene_id=None):
    inputs_module=module("inputs_024",HERE/"inputs.py")
    aliases=inputs_module.load(inputs_path)
    pool=aliases["scenes"]
    if scene_id:
        pool=[row for row in pool if row["id"]==scene_id]
    if mode=="preflight":
        pool=[row for row in pool if any(set(c["pair"])=={"Target","Competing_001"} for c in row["cases"])]
    if not pool:
        raise ValueError("no frozen scene in requested run")
    if mode!="preflight":
        preflight=read(verify(read(PRIVATE/"PREFLIGHT_PASS.json")["receipt"]))
        if not preflight["qualified_real_dual_tree"]:
            raise ValueError("no qualified actual dual tree preflight")
    root=PRIVATE/tag
    root.mkdir(parents=True,exist_ok=False)
    src=artifact(inputs_path)
    fresh(root/"PLAN.json",dict(input_manifest=src,mode=mode,order=[x["id"] for x in pool],
        required_real_preflight=mode!="preflight",warm=WARM,cold=COLD,original_budget_s=REQUEST_BUDGET,
        cold_boundaries="each case/arm has a fresh owned Blender and fresh stdio; report host+client and client-only",
        source=[artifact(HERE/name) for name in ("entry.py","entry_server.py","inputs.py")],
        controller_interpreter=artifact(PYTHON),process_interpreter=artifact(sys._base_executable)))
    results={}
    for scene in pool:
        folder=root/scene["id"]
        folder.mkdir()
        native=None
        started=time.perf_counter()
        current={"scene":scene["id"],"mode":mode}
        try:
            if mode=="replay":
                captures=verified_replay(scene)
                current["results"]=request_driver(folder,scene,None,mode,replay=captures)
            else:
                native,current["exclusive_Blender_start_wall_s"]=native_start(scene,folder/"native")
                current["Blender_runtime_pid"]=native.process.pid
                current["Blender_reopen"]=assert_snapshot(scene,native,folder)
                if mode=="cold":
                    current["initial_Blender_readback_close"]=native.close()
                    native=None
                current["results"]=request_driver(folder,scene,native,mode)
        except Exception as exc:
            current["error"]=dict(exception=repr(exc),traceback=traceback.format_exc())
        finally:
            if native is not None:
                current["Blender_close"]=native.close()
                current["Blender_source_hash_after_close"]=artifact(scene["blend"]["path"])
            current["wall_s"]=time.perf_counter()-started
            results[scene["id"]]=current
            fresh(folder/"SCENE.json",current)
    if mode=="preflight":
        one=next(iter(results.values()))
        verdict=one.get("results",{})
        preflight=fresh(root/"PREFLIGHT.json",dict(results=results,qualified_real_dual_tree=(
            verdict.get("valid") is True and verdict.get("path")=="dual_tree"
            and not one.get("error") and one.get("Blender_close",{}).get("process_reaped") is True)))
        if read(preflight["path"])["qualified_real_dual_tree"]:
            fresh(PRIVATE/"PREFLIGHT_PASS.json",dict(receipt=preflight))
        return preflight
    return fresh(root/"RECEIPT.json",dict(cycle_id=CYCLE,mode=mode,input_manifest=src,scenes=results))


def verified_replay(scene):
    packet=PRIVATE/"replay_inputs"/(scene["id"]+".json")
    return packet.resolve(strict=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("prepare","preflight","warm","cold","diagnostic","replay"))
    parser.add_argument("--tag")
    parser.add_argument("--inputs",type=Path,default=PRIVATE/"inputs/INPUTS.json")
    parser.add_argument("--scene")
    args=parser.parse_args()
    if args.mode=="prepare":
        prepare()
    else:
        if args.tag is not None and Path(args.tag).name!=args.tag:
            parser.error("tag must be a single private subdirectory")
        print(go(args.mode,args.tag or args.mode,args.inputs,args.scene),flush=True)


if __name__=="__main__":
    main()
