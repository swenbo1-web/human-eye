"""Freeze a single authorized 013 workload from independent evidence."""
from __future__ import annotations

import argparse
from pathlib import Path

from run_engineering_013 import RAW,HOLDOUT,checked,identity,read,save


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("readiness",type=Path)
    args = p.parse_args()
    ready_path = args.readiness.resolve(strict=True)
    if not ready_path.is_relative_to((RAW/"runtime").resolve()):
        raise ValueError("readiness_must_be_actual_013_local_receipt")
    files = {role:RAW/"engineering"/stage/(scope+"_score")/"RESULT.json"
             for role,stage,scope in (("dev_write","development","write"),("holdout_write","holdout","write"),
                                      ("holdout_read","holdout","read"))}
    grades = {name:read(path) for name,path in files.items() if path.is_file()}
    ready = read(ready_path)
    for key,score in grades.items():
        checked(score["archive"])
        checked(score["truth"])
        if score["status"]=="pass" and (score["supplied"]!=5 or any(r["status"]!="pass" for r in score["cases"])):
            raise ValueError("incomplete_passing_evidence")
    write_status = [grades.get(k,{}).get("status") for k in ("dev_write","holdout_write")]
    mode = "edit" if write_status==["pass","pass"] else "read_only"
    if mode=="read_only" and "fail" not in write_status:
        raise ValueError("both_modes_lack_a_closed_engineering_gate")
    if (grades["holdout_read"]["status"]!="pass" or ready["mode"]!=mode or ready["status"]!="pass"
            or ready["model_submissions"]!=0):
        raise ValueError("actual_entry_or_holdout_observation_has_not_passed")
    out = {"status":"pass","mode":mode,"public":identity(HOLDOUT),"readiness":identity(ready_path),
           "reason":"both_actual_write_suites_and_common_entry_passed" if mode=="edit" else
                    "independent_write_gate_failed_and_qualified_read_only_gate_passed",
           "slots":8,"one_fixed_mode":True,
           **{name:identity(path) if path.is_file() else None for name,path in files.items()}}
    print(save(RAW/"runtime/QUALIFIED_MODE.json",out))


if __name__=="__main__":
    main()
