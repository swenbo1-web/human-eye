"""Verify sealed 013 preview, save, independent readback and 012 reproduction identities."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from run_engineering_013 import RAW, checked, identity, read, save

OLD = RAW.parent/"M6-PLUGIN-CONTOUR-EDGE-012/engineering/development/attempt_001"


def assert_exact(a,b):
    with np.load(a,allow_pickle=False) as x,np.load(b,allow_pickle=False) as y:
        assert set(x.files)==set(y.files) and all(x[k].shape==y[k].shape and x[k].dtype==y[k].dtype
                      and x[k].tobytes()==y[k].tobytes() for k in x.files)


def scan_work(analysis_work):
    rows = {}
    for stage in ("contact_full","contact_selected"):
        folder = analysis_work/stage
        if not folder.is_dir():
            continue
        result = read(folder/"STDOUT.json")
        worker = read(folder/"PROCESS.json")
        assert worker["reaped"] and worker["exit_code"]==0
        scope = {}
        for tag in ("before","after"):
            scan = result[tag]
            scope[tag] = {k:scan[k] for k in ("candidate_complete","scan_complete","candidate_pairs",
                        "domain_pairs","exact_pair_tests","unaccounted_domain_pairs") if k in scan}
        rows[stage] = {"work":scope,"closure":worker,"raw":identity(folder/"STDOUT.json"),
                       "contacts":len(result["new_pairs"]),"changed_relations":len(result["changed_relations"])}
    return rows


def verify(phase,generation):
    root = RAW/"engineering"/phase
    report = root/generation/"RESULT.json"
    data = read(report)
    evidence = []
    for ref in data["slots"]:
        case_path = checked(ref)
        case = read(case_path)
        if case["status"]=="error":
            raise ValueError(f"native_error_{case['case']}")
        expected = case.get("expected_preview")
        analysis_work = case_path.parent/"analyze"
        row = {"case":case["case"],"status":case["status"],"case_receipt":ref,
               "candidate_ns":case["live"]["stage_ns"]["candidate_ns"],"complete_ns":case["complete_ns"],
               "contact":case["live"]["contact_summary"],"worker_runs":scan_work(analysis_work)}
        if expected:
            actual = checked(case["after"]["geometry"])
            assert_exact(checked(expected),actual)
            row["selected_preview_matches_reopen"] = True
            row["reopen"] = identity(actual)
        if phase=="development" and case["status"]=="local_deviation":
            old = read(OLD/case["case"]/"CASE.json")
            actual_before = checked(old["before"]["geometry"])
            actual_full = checked(old["after"]["geometry"])
            assert_exact(analysis_work/"PREVIEW_INPUT.npz",actual_before)
            assert_exact(analysis_work/"PREVIEW_FULL.npz",actual_full)
            row["reproduced_012_actual_full_coordinates_and_topology"] = True
            for which in ("before","after"):
                proof = read(analysis_work/"contact_full/STDOUT.json")
                row["full_"+which+"_exact_scan_status"] = proof[which]["scan_complete"]
        evidence.append(row)
    assert len(evidence)==5
    print(save(root/"NATIVE_PARITY.json",{"status":"pass","phase":phase,"archive":identity(report),"cases":evidence}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("development","holdout"))
    p.add_argument("generation")
    a=p.parse_args()
    verify(a.phase,a.generation)
