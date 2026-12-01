"""Compare independently reopened 023 vertices against each ordinary measurement row."""
from pathlib import Path
import sys

import numpy as np

from measure_fixture import pin, read, write


def reconcile(fixtures, runtime, result):
    evidence=read(fixtures/"QUALIFIED_INPUTS.json")
    cases={}
    for slot in sorted(runtime.iterdir()):
        reply=slot/"MEASURE.json"
        if not reply.is_file():
            continue
        measured=read(reply)
        if measured["status"]!="measured":
            cases[slot.name]={"ordinary_reply":pin(reply),"status":measured["status"],
                              "provided_no_target":measured.get("target_depth_mm") is None}
            continue
        family, case, _=slot.name.split("_",2)
        fixture=evidence[family][case]
        independent=read(fixture["strict_score"]["path"])
        target_delta=abs(measured["target_depth_mm"] - independent["registered_barycentric_target_mm"])
        # The Case s72 recovery casts the actual barycentric at the same ray
        # and uses the same native face. Its within-face witnesses can vary
        # slightly with intersection roundoff. Use the independently recorded
        # native point deltas and report the anchor comparison separately.
        threshold=measured["classification_threshold_mm"]
        mismatches=[]
        signed_errors=[]
        lateral_errors=[]
        unknown_count=0
        all_rows=measured.get("points",[])
        assert len(all_rows)==measured["coverage_points"]
        with np.load(independent["pointwise_arrays"]["path"],allow_pickle=False) as truth:
            for row in all_rows:
                index=row["vertex"]
                if row["classification"]=="unmatched":
                    assert row["signed_target_mm"] is None and row["lateral_mm"] is None
                    unknown_count+=1
                    continue
                d,l=truth["signed_mm"][index],truth["lateral_mm"][index]
                expected="remaining_dent" if d>threshold else "overshoot" if d < -threshold else "within_tolerance"
                if row["classification"]!=expected:
                    mismatches.append({"vertex":index,"ordinary":row["classification"],"native":expected})
                signed_errors.append(abs(row["signed_target_mm"]-d))
                lateral_errors.append(abs(row["lateral_mm"]-l))
        assert len(signed_errors)==measured["coverage_known"]
        cases[slot.name]=dict(
            ordinary_reply=pin(reply), independent_score=fixture["strict_score"],status="measured",
            returned_points_seen=len(all_rows),returned_known=len(signed_errors),returned_unknown=unknown_count,
            scope_of_check="Known rows matched by native ID. Unmatched rows disclosed with no values; standalone oracle does not qualify active scene visibility.",
            maximum_signed_mm_error=max(signed_errors,default=0), maximum_lateral_mm_error=max(lateral_errors,default=0),
            anchor_absolute_mm_error=target_delta,sign_class_mismatches=mismatches,
        )
    assert cases
    checked=[row for row in cases.values() if row["status"]=="measured"]
    out=dict(cases=cases, measured_cases=len(checked),
             known_rows=sum(row["returned_known"] for row in checked),
             unmatched_rows=sum(row["returned_unknown"] for row in checked),
             matching_classification_rows=sum(row["returned_known"]-len(row["sign_class_mismatches"]) for row in checked))
    print(write(result,out))


if __name__=="__main__":
    family, runtime, result=map(Path,sys.argv[1:4])
    reconcile(family,runtime,result)
