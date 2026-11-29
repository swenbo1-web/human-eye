"""Recover a missing optional normal receipt field from sealed native outputs."""
from __future__ import annotations

import argparse

import numpy as np

import run_engineering_013 as prior


def recover():
    root = prior.RAW/"engineering/development"
    original = root/"attempt_001/RESULT.json"
    value = prior.read(original)
    chosen = []
    corrected = []
    for ref in value["slots"]:
        path = prior.checked(ref)
        case = prior.read(path)
        if case["status"]!="error" or "controller_error" not in case:
            chosen.append(ref)
            continue
        if case["controller_error"].strip().splitlines()[-1]!="KeyError: 'proposal'":
            chosen.append(ref)
            continue
        live = case["live"]
        assert live["status"]=="no_change" and live["edit"]["native_vertices_changed"]==0 and "proposal" not in live
        before,after = (np.load(prior.checked(case[d]["geometry"]),allow_pickle=False) for d in ("before","after"))
        try:
            assert before.files==after.files and all(before[k].tobytes()==after[k].tobytes() for k in before.files)
        finally:
            before.close()
            after.close()
        processes = [prior.read(path.parent/name/"PROCESS.json") for name in ("analyze","current_readback","saved_readback")]
        assert all(p["exit_code"]==0 and p["reaped"] and p["unchanged_input"] for p in processes)
        assert processes[0]["pid"]!=processes[2]["pid"]
        preserved = {**case,"status":"no_change","prior_controller_receipt":ref,
                     "optional_receipt_recovered_from_same_raw":True,"expected_preview":None}
        preserved.pop("controller_error")
        selected = prior.save(path.parent/"CASE_RECOVERED.json",preserved)
        corrected.append(selected)
        chosen.append(selected)
    assert len(corrected)==2
    output = root/"receipt_recovery_001"
    output.mkdir(exist_ok=False)
    print(prior.save(output/"RESULT.json",{**value,"slots":chosen,"original":prior.identity(original),
          "same_raw_recovered_flaws":corrected,"recovery_source":prior.identity(__file__),
          "additional_blender_or_model_calls":0}))


def run_holdout(generation,score):
    original_job = prior.run_job

    def after_job(*args,**kwargs):
        value = original_job(*args,**kwargs)
        if value["status"]=="no_change" and "proposal" not in value:
            return {**value,"proposal":None}
        return value

    prior.run_job = after_job
    prior.run("holdout",generation,score)
    folder = prior.RAW/"engineering/holdout"/generation
    prior.save(folder/"DRIVER_OPTIONAL_FIELD.json",{"wrapper":prior.identity(__file__),
          "route":"optional proposal field default for unchanged results, native files unmodified"})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("recover-development","run-holdout"))
    p.add_argument("--generation",default="attempt_001")
    p.add_argument("--development-score",type=prior.Path)
    args=p.parse_args()
    if args.mode=="recover-development":
        recover()
    else:
        if args.development_score is None:
            p.error("the independent development gate is required")
        run_holdout(args.generation,args.development_score)
