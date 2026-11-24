"""Post-primary standalone actual archive fixed-threshold inheritance control.

Eight ordinary production processes: A/B/C/D x brief/full, each consuming the
original027 BASE, REPEAT, EDIT wires at2mm. C equals unchanged B for this single
fixed threshold; no future threshold premise is used. Never a primary timing.
"""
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

HERE=Path(__file__).resolve().parent
PRIVATE=HERE/"private"

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

driver=load("_fixed033_driver",HERE/"driver.py")
legacy=load("_fixed033_inputs027",HERE.parent/"m6_bounded_surface_scan_027/inputs.py")
old=driver.old

class Client(old.Client):
    def __init__(self,arm,folder):
        self.folder=folder;folder.mkdir(parents=True);runtime=(PRIVATE/"runtime"/("B"if arm=="C"else arm)/"repo").resolve(strict=True)
        self.audit=folder/"AUDIT.jsonl";self.config=folder/"CONFIG.json"
        driver.save(self.config,dict(schema_version="1.0",enabled=True,observe_on_prompt=False,project_root=str(runtime),
            state_file=str(folder/"STATE.json"),audit_file=str(self.audit),request_budget_s=30.,blender=dict(host="127.0.0.1",port=9,timeout_s=30.)))
        self.stderr=(folder/"STDIO.stderr").open("xb")
        args=[str(Path(sys._base_executable).resolve()),"-I","-B","-X","utf8",str(HERE/"edit_entry.py"),str(runtime),
            str(self.config),str(legacy.DEFAULT),str(Path(sys.prefix)/"Lib/site-packages"),driver.artifact(legacy.DEFAULT)["sha256"],arm]
        env={k:v for k,v in os.environ.items()if not k.upper().startswith(("HUMAN_EYE_","PYTHON"))}
        env.update({k:"1"for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS")})
        self.responses=queue.Queue();self.seq=0;self.wire=[];self.started=time.perf_counter_ns()
        self.worker=subprocess.Popen(args,cwd=runtime,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.stderr,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.reader=threading.Thread(target=self.receive,daemon=True);self.reader.start()

def sequence(arm,detail,folder):
    mark=time.perf_counter_ns();peer=Client(arm,folder);rows={};error=None
    try:
        peer.initialize()
        for frame in ("BASE","REPEAT","EDIT"):
            row=peer.observe(old.request(detail));row["timing"]["body_decoded_closed_ns"]=time.perf_counter_ns();rows[frame]=row
            assert not row["tool_error"]and row["rpc_error"]is None,(frame,row["result"])
    except Exception:error=traceback.format_exc()
    finally:
        before_EOF=driver.counters(peer.worker.pid);code=peer.close();final_cpu=driver.owned_process_times(peer.worker)
    audits=old.helpers.events(peer.audit)if peer.audit.exists()else[];observed=[e for e in audits if e.get("event")=="observe"]
    if len(observed)!=len(rows):error=(error or"")+"\nobservation audit count differs"
    checks={}
    for (frame,row),event in zip(rows.items(),observed):
        row["work"]=event["task_work"]
        try:
            old.validate(frame,row,detail)
            checks[frame]=legacy.verify(legacy.DEFAULT,frame,row["result"],row["work"],detail)
        except Exception:error=(error or"")+"\n"+traceback.format_exc()
    result=dict(status="pass"if error is None and code==0 else"fail",arm=arm,detail=detail,rows=rows,checks=checks,error=error,
        replay=driver.read(folder/"REPLAY.json")if(folder/"REPLAY.json").exists()else None,
        close=driver.read(folder/"CLOSE.json"),child_final_process_times=final_cpu,before_EOF=before_EOF,
        full_lifecycle_ns=time.perf_counter_ns()-mark,not_primary_timing=True)
    ref=driver.save(folder/"SEQUENCE.json",result);return result,ref

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("tag");p.add_argument("--freeze",type=Path,required=True);a=p.parse_args()
    assert a.tag and all(c.isalnum()or c in"_-"for c in a.tag)
    frozen=driver.read(a.freeze);driver.verify_freeze(frozen);legacy.load()
    out=PRIVATE/"controls"/a.tag;out.mkdir(parents=True,exist_ok=False)
    refs={n:driver.artifact(HERE/n)for n in ("edit_control.py","edit_entry.py","driver.py")}
    plan=driver.save(out/"PLAN.json",dict(kind="separate_archived_fixed2mm_BASE_REPEAT_EDIT_control_not_primary_timing",
        freeze=driver.artifact(a.freeze),sources=refs,legacy_manifest=driver.artifact(legacy.DEFAULT),legacy_adapter_source=driver.artifact(legacy.__file__),
        details=["brief","full"],arms=list("ABCD"),C="identical B at the only fixed threshold; no max-prime/future-knowledge",
        frames=["BASE","REPEAT","EDIT"],Blender=0,primary_timing=False))
    receipts={};report=dict(status="fail",plan=plan,sequences=receipts,Blender=0,production_sequences=0)
    try:
        for detail in ("brief","full"):
            variants={}
            for arm in "ABCD":
                variants[arm],ref=sequence(arm,detail,out/detail/arm);receipts[detail+"_"+arm]=ref;report["production_sequences"]+=1
            for arm,seq in variants.items():
                assert seq["status"]=="pass",seq["error"]
                for frame in ("BASE","REPEAT","EDIT"):
                    assert driver.public(seq["rows"][frame]["result"])==driver.public(variants["A"]["rows"][frame]["result"]),(detail,arm,frame)
        driver.verify_freeze(frozen)
        for ref in refs.values():driver.verify(ref)
        report.update(status="pass",ordinary_responses=24,only_Obj008_edit_bound_by_original027_manifest=True,
            complete276_pair_domain_each_response=True,repeated_fixed_threshold_zero_kernel_control=True,
            original_raw_wire_and_native_truth_verified=True)
    except Exception:report["traceback"]=traceback.format_exc()
    ref=driver.save(out/"RESULTS.json",report);print(json.dumps(dict(status=report["status"],receipt=ref)))
    return int(report["status"]!="pass")

if __name__=="__main__":raise SystemExit(main())
