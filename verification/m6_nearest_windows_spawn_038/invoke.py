"""Run the predeclared 038 serial-following pair from a quiet Windows slot."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import time

from evidence import HERE, PYTHON, RAW, pin, read, save
from resources import cpu_from_handle


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window",required=True,type=Path)
    parser.add_argument("--tag",default="initial",choices=("initial","recovery_01"))
    parser.add_argument("--group",nargs="+",choices=("D48","Assembly"),default=("D48","Assembly"))
    parser.add_argument("--arm",nargs="+",choices=("A","S1"),default=("A","S1"))
    args=parser.parse_args()
    window=read(args.window)
    assert window["status"]=="available" and window["cycle_id"]=="M6-038-NEAREST-WINDOWS-SPAWN"
    assert time.time()-window["time_unix"]<120
    group=args.group
    arms=args.arm
    plan={"tag":args.tag,"window":pin(args.window),
          "admission_stop":pin(RAW/"admission/ADMISSION_FINAL_GATE.json"),
          "source_oracle":pin(RAW/"archive/ASSEMBLY_TRUTH.json"),
          "capture":pin(RAW/"capture/INPUTS.json"),
          "driver":pin(HERE/"run.py"),"worker":pin(HERE/"spawn_worker.py"),"contract":pin(HERE/"TASK.md"),
          "order":[[g,a] for a in arms for g in group],"execution":"new main process per arm, original default ReadContext per workload",
          "S2":{"status":"not_admissible","emitted_jobs":0},"S4":{"status":"not_admissible","emitted_jobs":0}}
    outer=RAW/"schedule"/args.tag
    outer.mkdir(parents=True,exist_ok=False)
    save(outer/"PLAN.json",plan)
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("HUMAN_EYE_","PYTHON"))}
    env["HE038_CONTROLLER_PID"]=str(os.getpid())
    for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        env[key]="1"
    answers=[]
    for g,a in plan["order"]:
        if a=="S1":
            for frozen_group in group:
                gate=read(outer/(frozen_group+"_A_QUALIFICATION.json"))
                assert gate["status"]=="pass"
        argv=[str(PYTHON),"-E","-s","-B","-X","utf8",str(HERE/"run.py"),"--group",g,"--arm",a,"--tag",args.tag]
        label=g+"_"+a
        stdout,stderr=outer/(label+".stdout"),outer/(label+".stderr")
        start=time.perf_counter_ns()
        with stdout.open("xb") as output, stderr.open("xb") as error:
            with subprocess.Popen(argv,cwd=outer,env=env,stdout=output,stderr=error,
                    creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                save(outer/(label+"_LAUNCH.json"),{"popen_pid":proc.pid,"argv":argv,"opened_at_ns":start})
                code=proc.wait()
                elapsed=time.perf_counter_ns()-start
                process_cpu=cpu_from_handle(int(proc._handle))
        row={"group":g,"arm":a,"exit_code":code,"start_to_parent_reap_ns":elapsed,
               "process_handle_cpu_ns":process_cpu,"stdout":pin(stdout),"stderr":pin(stderr)}
        answers.append(save(outer/(label+"_EXIT.json"),row))
        print(label,"pass" if code==0 else "fail",flush=True)
        if code!=0:
            save(outer/"RESULT.json",{"status":"fail","completed":answers,"failed":[g,a]})
            return 1
        if a=="A":
            from summarize import exact_key, workload_truth
            cast=RAW/"slots"/g/args.tag/a
            cold=read(cast/"cold/RUN.json")
            warm=read(cast/"warm/RUN.json")
            expected_names,distance,square,truth,_=workload_truth(g,"cold")
            items=[row for row in cold["work"] if "compute_wall_ns" in row]
            exact=[row for row in items if row["result_valid"] and row["work"]["surface_work"]["narrow_phase_pairs"]>0]
            assert len(exact)>=4 and len(items)==len(exact) and not warm["work"]
            assert [r["name"] for r in cold["public"]["nearest_objects"]]==expected_names
            assert cold["public"]["distance_m"]==distance and min(exact_key(row["exact_rank_key"]) for row in items)==square
            save(outer/(g+"_A_QUALIFICATION.json"),{"status":"pass","actual_positive_narrow_misses":len(exact),
                 "actual_precision_misses":len(items),"volatile_pair_states":"original context; no cache clearing",
                 "truth":truth,"cold":pin(cast/"cold/RUN.json"),"warm":pin(cast/"warm/RUN.json"),
                 "parallel_eligibility":False,"scope":"one-at-a-time original precision admissions"})
    save(outer/"RESULT.json",{"status":"pass","completed":answers,"requested":plan["order"]})
    return 0


if __name__=="__main__":
    raise SystemExit(main())
