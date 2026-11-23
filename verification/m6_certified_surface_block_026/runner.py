"""Own source checkout, numerical gates, and fresh-process 026 timing."""
import argparse
from collections import Counter
from fractions import Fraction as F
import hashlib
from pathlib import Path
import json
import os
import statistics
import subprocess
import sys
import time
import zipfile

HERE=Path(__file__).resolve().parent
PRIVATE=HERE/"private"
ROOT=HERE.parents[1]
RUNTIME=PRIVATE/"product"
BASE="d0700d15e229578bbb090a2043df9885338bc953"
CONTRACT="1301df232c5f41113a47e14acc42e6ae3028ee62"
PRODUCT="e800667077a6c390dbc1f49aa46ba9a01b153de5"
BLOB="e357a3b524cde950ee73d10df5f52e82903bfff1"
CYCLE="M6-CERTIFIED-SURFACE-BLOCK-026"
P1=Path("D:/he_m4_yanyite_opposite_direction_product_native_001/slots/P1/initial_capture/TERMINAL_SOURCE.json")
P1_SHA="d4363d9a84c9338b7140b9ec950f2d8d6b9d27b9880fdec0d97ce1275bde0387"
MODEL="0135bbc4-c6c7-4003-a402-6f2e0283497d"
ORDERS=("ARP","RPA","PAR","APR","PRA","RAP")
POSITIONS=tuple(((13+i,128),(4+(3*i+r)%8,64),(0,1)) for r in range(8) for i in range(8))
ANCHORS=(0,7,15,31,47,63)
PREFIX=(1,8,32,64)
TAU=F(1,512)
READONLY_PYTHON=Path("D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe")
sys.path.insert(0,str(HERE))
for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[key]="1"


def artifact(path):
    path=Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest=hashlib.file_digest(stream,"sha256").hexdigest()
    return dict(path=str(path),bytes=path.stat().st_size,sha256=digest)


def verify(ref):
    new=artifact(ref["path"])
    if any(new[key]!=ref[key] for key in ("bytes","sha256")):
        raise ValueError("bound evidence changed: "+str(ref["path"]))
    return Path(new["path"])


def encode(obj):
    def unsupported(value):
        if isinstance(value,F):
            return str(value)
        if hasattr(value,"item"):
            return value.item()
        raise TypeError(type(value).__name__)
    return json.dumps(obj,default=unsupported,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf8")


def read(path):
    return json.loads(Path(path).read_bytes())


def fresh(path,value):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value)+b"\n")
    return artifact(path)


def python_identity():
    return dict(executable=artifact(sys._base_executable) if os.name=="nt" else artifact(sys.executable),
        version=sys.version,threads=1)


def plan():
    import platform
    start=time.perf_counter()
    base=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    branch=subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()
    if (base,branch)!=(BASE,"codex/m6-model-selection-001"):
        raise ValueError("unexpected 026 implementation lineage")
    old=artifact(P1)
    if old["sha256"]!=P1_SHA:
        raise ValueError("fixed archive source mismatched")
    names=("human_eye_plugin","human_eye_module1_operators","human_eye_hook.py",
        "human_eye_foveated_renderer.py","native_3d_spatial_scratchpad.py","module_2_low_token_mcp_scene_bridge.py",
        "module_3_1_mcp_protocol_ipc_engine.py","module_3_2_vlm_grounding_closed_loop_agent.py",
        "module_3_3_closed_loop_control_engine.py","pyproject.toml","README.md")
    RUNTIME.mkdir(parents=True,exist_ok=False)
    pack=PRIVATE/"EXACT_KERNEL_SOURCE.zip"
    subprocess.run(["git","archive","--format=zip",f"--output={pack}",PRODUCT,"--",*names],cwd=ROOT,check=True)
    expected={}
    for line in subprocess.check_output(["git","ls-tree","-rz",PRODUCT,"--",*names],cwd=ROOT).split(b"\0"):
        if line:
            meta,name=line.split(b"\t")
            expected[name.decode()]=meta.split()[2].decode()
    files={}
    with zipfile.ZipFile(pack) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            path=(RUNTIME/entry.filename).resolve()
            if not path.is_relative_to(RUNTIME):
                raise ValueError("source zip path escaped isolated root")
            data=z.read(entry)
            blob=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
            if expected[entry.filename]!=blob:
                raise ValueError("Git blob mismatch")
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open("xb") as out:
                out.write(data)
            files[entry.filename]=dict(blob=blob,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
    if set(files)!=set(expected) or files["human_eye_plugin/surface_proximity.py"]["blob"]!=BLOB:
        raise ValueError("incomplete original exact runtime")
    contract=subprocess.check_output(["git","show",CONTRACT+":docs/M6_CERTIFIED_SURFACE_BLOCK_026_TASK.md"],cwd=ROOT)
    schedule=dict(cycle_id=CYCLE,base=BASE,contract=CONTRACT,contract_sha256=hashlib.sha256(contract).hexdigest(),
        product=PRODUCT,product_source_tree=files,git_archive=artifact(pack),truth_source=old,model=MODEL,
        posed_translation_numerators_denominators=POSITIONS,tau_m=str(TAU),orders=ORDERS,independent_positions=ANCHORS,
        timed_prefixes=PREFIX,tree_block_rule="first original BVH node at or below 32 triangle rows",
        runtime_scope="one fresh sequential OS process and empty caches per arm per round; no cached query answers; persistent same-source tree and reusable certificates within that arm",
        resource_scope="cold local sealed JSON read/hash, verification/decode, normalized binary64 and exact integer tree, arm-specific queries and written JSON-line receipts are charged",
        clock="same host monotonic clock across controller and worker",
        gate_rule="P exact full equivalence and at least .10 paired median with at least five wins out of six versus the faster qualified A/R at index 64",
        machine=dict(os=platform.platform(),python=python_identity()),
        preparation_wall_s=time.perf_counter()-start)
    print(fresh(PRIVATE/"PLAN.json",schedule),flush=True)


def verify_runtime():
    record=read(PRIVATE/"PLAN.json")
    for relative,expected in record["product_source_tree"].items():
        now=artifact(RUNTIME/relative)
        if any(now[key]!=expected[key] for key in ("bytes","sha256")):
            raise ValueError("isolated original source was changed")
    sys.path.insert(0,str(RUNTIME))
    from human_eye_plugin import surface_proximity
    if not Path(surface_proximity.__file__).resolve().is_relative_to(RUNTIME):
        raise ValueError("kernel module loaded outside the frozen original source")
    return surface_proximity


def read_source(manifest):
    import numpy as np
    mark=time.perf_counter()
    raw=Path(manifest["files"]["source_json"]["path"]).read_bytes()
    loaded=time.perf_counter()
    if hashlib.sha256(raw).hexdigest()!=P1_SHA:
        raise ValueError("read source SHA disagrees with the frozen P1 archive")
    checked=time.perf_counter()
    payload=json.loads(raw)
    decoded=time.perf_counter()
    if (payload["source"]["frame"],payload["source"]["scale_length"])!=(1,1):
        raise ValueError("unsupported preserved coordinate frame")
    source=next(x for x in payload["objects"] if x["name"]==MODEL)
    cube=next(x for x in payload["objects"] if x["name"]=="Cube")
    def item(row,suffix):
        data=row["evaluated"]
        vertices=np.asarray(data["vertices_world_m"],dtype=np.float64)
        faces=np.asarray(data["triangles"],dtype=np.int64)
        vertices.flags.writeable=False
        faces.flags.writeable=False
        return dict(vertices_world=vertices,faces=faces,source_key=P1_SHA+"/"+row["object_id"]+suffix,
            generation=manifest["geometry_generation_key"])
    source_item=item(source,"")
    cube_item=item(cube,"")
    for label,value in (("source",source_item),("cube",cube_item)):
        for suffix,key in (("vertices_f64","vertices_world"),("faces_i64","faces")):
            ref=manifest["arrays"][label+"_"+suffix]
            if hashlib.sha256(value[key].tobytes(order="C")).hexdigest()!=ref["sha256"]:
                raise ValueError("decoded world array differs from the frozen geometry")
    if (source_item["vertices_world"].shape,source_item["faces"].shape)!=((27304,3),(53264,3)):
        raise ValueError("archive roles or ordered source array count changed")
    normalized=time.perf_counter()
    return source_item,cube_item,dict(json_read_s=loaded-mark,sha256_s=checked-loaded,
        json_decode_s=decoded-checked,world_array_normalize_s=normalized-decoded,
        source_packet_bytes=len(raw))





def memory():
    from ctypes import Structure, WinDLL, POINTER, sizeof, byref, c_size_t, get_last_error
    from ctypes.wintypes import DWORD, HANDLE
    class Counters(Structure):
        _fields_=[("cb",DWORD),("faults",DWORD)]+[(name,c_size_t) for name in
            ("peak","working","peak_paged","paged","peak_nonpaged","nonpaged","page","peak_page")]
    system=WinDLL("kernel32",use_last_error=True)
    system.GetCurrentProcess.restype=HANDLE
    ps=WinDLL("psapi",use_last_error=True)
    ps.GetProcessMemoryInfo.argtypes=(HANDLE,POINTER(Counters),DWORD)
    metric=Counters()
    metric.cb=sizeof(metric)
    if not ps.GetProcessMemoryInfo(system.GetCurrentProcess(),byref(metric),metric.cb):
        return dict(reason=get_last_error())
    return dict(process_peak_working_set_bytes=metric.peak,process_current_working_set_bytes=metric.working,
        process_private_commit_bytes=metric.page,page_faults=metric.faults)


def bound_inputs():
    path=PRIVATE/"inputs/INPUTS.json"
    m=read(path)
    values=tuple(tuple(F(n,row["translation_denominator"]) for n in row["translation_numerators"])
        for row in m["queries"])
    contract_values=tuple(tuple(F(n,d) for n,d in xyz) for xyz in POSITIONS)
    if values!=contract_values or tuple(m["independent_check_indices"])!=ANCHORS:
        raise ValueError("archived workload order or independent positions changed")
    return m,values


def checkpoint_for(kernel,deadline):
    def checkpoint(stage):
        if time.perf_counter_ns()>=deadline:
            raise kernel._DomainError("original_30_second_query_deadline:"+str(stage))
    return checkpoint


def run_one(engine,kernel,surface,other,tau,arm,translation,*,diagnostics=False):
    beginning,cpu=time.perf_counter_ns(),time.process_time_ns()
    try:
        result=engine.query(surface,other,tau,mode=arm,translation=translation,
            checkpoint=checkpoint_for(kernel,beginning+30*10**9),diagnostics=diagnostics)
    except kernel._DomainError as exc:
        result=dict(status="UNKNOWN",reason=str(exc),outer_budget_stop=True)
    return result,beginning,time.perf_counter_ns(),time.process_time_ns()-cpu


def worker(arm,folder,quality_evidence=False):
    # Parent creates the directory exclusively, before the cold process start.
    from coverage import build_certificate
    from engine import Engine
    before=time.perf_counter_ns()
    p=read(PRIVATE/"EXECUTION_FREEZE.json")
    for ref in p["code"]:
        verify(ref)
    verify(p["inputs"])
    kernel=verify_runtime()
    ready=time.perf_counter_ns()
    manifest,positions=bound_inputs()
    source,_,cold=read_source(manifest)
    engine=Engine(kernel,coverage_factory=build_certificate)
    pre=time.perf_counter_ns()
    surfaces=engine.prepare_sources([source],frame_dyadics=(TAU,*[value for xyz in positions for value in xyz]))
    ended=time.perf_counter_ns()
    surface=surfaces[0]
    fresh(folder/"PREPARE.json",dict(cycle_id=CYCLE,arm=arm,wall_ns=ended-before,
        code_and_runtime_verify_ns=ready-before,source_read_and_normalize=cold,surface_prepare_ns=ended-pre,
        preparation=engine.preparation,memory=memory(),source_key=source["source_key"]))
    result_path=folder/"ANSWERS.jsonl"
    measurement_path=folder/"TIMING.jsonl"
    states=Counter()
    all_published=0
    with result_path.open("xb") as answers,measurement_path.open("xb") as timeline:
        for index,position in enumerate(positions):
            result,t0,t1,cpu=run_one(engine,kernel,surface,surface,TAU,arm,position,diagnostics=quality_evidence)
            status=str(result["status"]).upper()
            p0=time.perf_counter_ns()
            raw=encode(dict(index=index,translation=list(map(str,position)),arm=arm,answer=result))+b"\n"
            answers.write(raw)
            answers.flush()
            published=time.perf_counter_ns()
            timeline.write(encode(dict(index=index,start_ns=t0,engine_finished_ns=t1,
                published_ns=published,query_wall_ns=t1-t0,json_pack_and_flush_ns=published-p0,
                query_CPU_ns=cpu,answer_bytes=len(raw),memory=memory()))+b"\n")
            timeline.flush()
            states[status]+=1
            all_published=published
    fresh(folder/"WORKER.json",dict(arm=arm,count=sum(states.values()),histogram=dict(states),
        answer_file=artifact(result_path),timings=artifact(measurement_path),
        last_published_ns=all_published,process_cpu_s=time.process_time(),memory=memory(),
        runtime_preparation=artifact(folder/"PREPARE.json"),
        retained=engine.retained_summary(deep=True)))
    if quality_evidence and arm=="P":
        fresh(folder/"PARTITION.json",dict(source_key=surface.source_key,certification_key=surface.certificate_key,
            generation=surface.generation,factor=surface.factor,origin=surface.origin,geometry_sha256=surface.geometry_sha256,
            block_rows=[block.rows for block in surface.blocks]))
        fresh(folder/"INTEGER_GEOMETRY.json",dict(vertices=surface.vertices_int,faces=surface.faces,native_rows=surface.native_rows))
        fresh(folder/"COVERAGE_CERTIFICATES.json",dict(certificates={str(key):cert.to_dict() for key,cert in surface.certificates.items()},
            refusals=surface.certificate_refusals))

    print({"arm":arm,"histogram":dict(states)},flush=True)


def json_lines(path):
    with Path(path).open("rb") as stream:
        return [json.loads(line) for line in stream]


def launch(arm,folder,quality_evidence=False):
    folder.mkdir(parents=True,exist_ok=False)
    argv=[str(READONLY_PYTHON),"-I","-B","-X","utf8",str(HERE/"runner.py"),"worker",str(folder),"--arm",arm]
    if quality_evidence:
        argv.append("--quality-evidence")
    start=time.perf_counter_ns()
    with (folder/"STDOUT.log").open("xb") as out,(folder/"STDERR.log").open("xb") as err:
        process=subprocess.run(argv,cwd=HERE,stdout=out,stderr=err,check=False,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    ended=time.perf_counter_ns()
    receipt=dict(arm=arm,argv=argv,controller_spawn_mark_ns=start,process_end_mark_ns=ended,
        wall_s=(ended-start)/1e9,process_status=process.returncode,stdout=artifact(folder/"STDOUT.log"),
        stderr=artifact(folder/"STDERR.log"),completed=False)
    if (folder/"WORKER.json").is_file() and process.returncode==0:
        output=read(folder/"WORKER.json")
        timing=json_lines(verify(output["timings"]))
        if [x["index"] for x in timing]!=list(range(64)):
            raise ValueError("worker changed the frozen query order")
        values={str(n):(timing[n-1]["published_ns"]-start)/1e9 for n in PREFIX}
        if values["1"]<=0. or values["64"]>receipt["wall_s"]:
            raise ValueError("worker/controller monotonic timebase disagrees")
        receipt.update(completed=True,worker=artifact(folder/"WORKER.json"),end_to_end_prefix_s=values,
            process_cpu_s=output["process_cpu_s"],memory=output["memory"],histogram=output["histogram"])
    fresh(folder/"PROCESS.json",receipt)
    print({"arm":arm,"label":str(folder.relative_to(PRIVATE)),"completed":receipt["completed"],
        "wall_s":receipt["wall_s"],"histogram":receipt.get("histogram")},flush=True)
    return receipt


def freeze_executable():
    verify_runtime()
    manifest=PRIVATE/"inputs/INPUTS.json"
    _,positions=bound_inputs()
    if len(set(positions))!=64 or read(manifest)["gate"] is None:
        raise ValueError("fixed workload is incomplete")
    source_names=("runner.py","engine.py","coverage.py","inputs.py","oracle.py")
    optional=[name for name in ("quality.py",) if (HERE/name).exists()]
    print(fresh(PRIVATE/"EXECUTION_FREEZE.json",dict(cycle_id=CYCLE,plan=artifact(PRIVATE/"PLAN.json"),
        code=[artifact(HERE/name) for name in (*source_names,*optional)],inputs=artifact(manifest),
        original_kernel_blob=BLOB,per_query_deadline_s=30,original_pair_and_work_limits=True,
        shared_frozen_preparation_budget_units=32000000,
        timing_scoring_start="controller immediately before spawning, includes isolated Python startup",
        timing_scoring_stop="query result JSON line flushed into durable process-local evidence stream; no fsync",
        per_query_phase_memory="current and peak Windows process working set at each publish")))


def workload(stage,tag):
    if not tag or Path(tag).name!=tag or tag in (".",".."):
        raise ValueError("single fresh output tag required")
    if stage=="timing":
        gate=read(PRIVATE/"QUALITY_GATE.json")
        if not gate.get("quality_gate_passed"):
            raise ValueError("quality gate did not pass before timing")
        verify(gate["execution_freeze"])
    directory=PRIVATE/tag
    directory.mkdir(parents=True,exist_ok=False)
    freeze=read(PRIVATE/"EXECUTION_FREEZE.json")
    for ref in freeze["code"]:
        verify(ref)
    orders=ORDERS if stage=="timing" else ("ARP",)
    attempt=fresh(directory/"PLAN.json",dict(cycle_id=CYCLE,stage=stage,order=orders,freeze=artifact(PRIVATE/"EXECUTION_FREEZE.json")))
    packets={}
    stop=False
    for repeat,order in enumerate(orders,1):
        row={}
        for arm in order:
            folder=directory/f"{repeat:02d}_{arm}"
            actual=launch(arm,folder,quality_evidence=stage=="correctness")
            row[arm]=artifact(folder/"PROCESS.json")
            if not actual["completed"]:
                stop=True
                break
        packets[str(repeat)]=row
        if stop:
            break
    print(fresh(directory/"RUN.json",dict(cycle_id=CYCLE,attempt=attempt,stage=stage,
        all_frozen_rounds_ran=not stop and len(packets)==len(orders),rounds=packets)),flush=True)
    return 2 if stop else 0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("plan","freeze","correctness","timing","worker"))
    parser.add_argument("label",nargs="?")
    parser.add_argument("--arm",choices=tuple("ARP"))
    parser.add_argument("--quality-evidence",action="store_true")
    option=parser.parse_args()
    if option.stage=="worker":
        worker(option.arm,Path(option.label),quality_evidence=option.quality_evidence)
    elif option.stage=="plan":
        plan()
    elif option.stage=="freeze":
        freeze_executable()
    else:
        raise SystemExit(workload(option.stage,option.label or option.stage))


if __name__=="__main__":
    main()
