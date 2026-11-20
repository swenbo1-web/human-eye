"""Common measured 009 case entry point. Assessment follows the all-case seal."""

import argparse
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import PYTHON, read, write
from transfer_binding import all_sealed, bound, bound_absolute, case_directory


def monitored(case_id, phase, script, *args):
    prefix = "case_"+case_id+"_"+phase+"_"
    prior = sorted((HERE/"private/measured").glob(prefix+"*.json"))
    label = prefix+str(len(prior)+1).zfill(2)
    command=[str(PYTHON),"-I","-B","-X","utf8",str(HERE/"run_measured.py"),"--label",label,script,*map(str,args)]
    subprocess.run(command,check=True,cwd=HERE.parents[1])
    return bound_absolute(HERE/"private/measured"/(label+".json"))


def execute(case_id, action):
    started,cpu=time.perf_counter(),time.process_time()
    entered=time.time()
    case=case_directory(case_id)
    prereg=read("EXECUTION_FREEZE.json")
    for item in prereg["files"]:
        bound(item)
    inputs=next(row for row in prereg["cases"] if row["case_id"]==case_id)
    if bound(inputs["inputs"])!=case/"INPUTS.json":
        raise ValueError("case_binding_changed")
    jobs=[]
    done=case/("GENERATION.json" if action=="generate" else "ASSESSMENT.json")
    if action=="generate":
        if (HERE/"ALL_PROPOSALS_FREEZE.json").exists():
            raise ValueError("generation_closed_by_four_case_freeze")
        proposal=case/"PROPOSAL_FREEZE.json"
        if proposal.exists():
            bound(read(proposal)["payload"])
            return
        if not (case/"WEIGHTS.json").exists():
            jobs.append(monitored(case_id,"weights","weights.py","--case",case))
        if not (case/"PROBES.json").exists():
            jobs.append(monitored(case_id,"probes","engine.py","probes","--case",case_id))
        if not (case/"SOLUTION.json").exists():
            jobs.append(monitored(case_id,"solve","solver.py","--case",case))
        jobs.append(monitored(case_id,"freeze","freeze_transfer.py","proposal","--case",case_id))
        output=proposal
    elif action=="finish":
        seal=all_sealed()
        item=next(row for row in seal["cases"] if row["case_id"]==case_id)
        if item["status"]!="proposal_frozen":
            raise ValueError("frozen_generation_failure_excluded_from_saved_output_but_retained_in_denominator")
        if done.exists():
            bound(read(done)["output"])
            print(dict(case=case_id,status="assessment_reused"))
            return
        if not (case/"FINAL.json").exists():
            jobs.append(monitored(case_id,"final","engine.py","final","--case",case_id))
        output=case/"EVALUATION.json"
        if not output.exists():
            jobs.append(monitored(case_id,"eval","evaluate_transfer.py","--case",case_id,
                "--all-freeze",HERE/"ALL_PROPOSALS_FREEZE.json","--binding",item["evaluation_binding"]["path"],
                "--final",case/"FINAL.json","--output",output))
    else:
        all_sealed()
        jobs.append(monitored(case_id,"reuse","engine.py","final","--case",case_id))
        output=case/"FINAL_REUSE.json"
        done=case/"REUSE.json"
        if done.exists():
            bound(read(done)["output"])
            return
    result=dict(case_id=case_id,action=action,status="completed",entry_epoch=entered,completed_epoch=time.time(),
        output=bound_absolute(output),started_jobs=jobs,wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,
        cost_scope="This measured serial case segment encloses its measured numerical/engine children. Do not add the same children again.")
    write(done,result)
    print(dict(case=case_id,action=action,wall_s=result["wall_s"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("generate","finish","reuse"))
    parser.add_argument("--case",required=True)
    args=parser.parse_args()
    execute(args.case,args.phase)
