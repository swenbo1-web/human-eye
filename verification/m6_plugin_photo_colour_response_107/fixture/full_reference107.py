"""Only for the separate legacy complete-texture controls, after the photo experiments freeze."""
from context107 import ROOT, PREV, FIX, exact, pin, save, read
from pathlib import Path
from time import perf_counter
import sys


def stable(x):
    if isinstance(x,list):
        return [stable(z) for z in x]
    if isinstance(x,dict):
        return {k:stable(v) for k,v in x.items() if not k.endswith(("_ns","_s"))}
    return x


def evidence(which):
    stage=ROOT/"engineering/full_reference"/("b_"+which+"_001")/"texture"
    assert stage.resolve().is_relative_to(ROOT/"engineering/full_reference")
    log=read(stage/"RESULT.json")
    old=PREV/"engineering"/("b_save_001" if which=='artec' else "b_lee_001")/"texture"
    snapshots=[]
    shape=[]
    for group in (old,stage):
        row=read(group/"RESULT.json")
        observed=exact(row["assessment"])
        assert observed.parent==group
        response=read(observed)
        receipt=response["value"]
        fp=receipt["footprint"]
        assert fp["coverage_complete"] and fp["linear_sampling"]["filter"]=="Linear"
        assert fp["proposed_texels"]==len(fp["proposed"])>0
        records={tuple(p["texel_top_left"]):p["native_faces"] for p in fp["proposed"]}
        assert len(records)==len(fp["proposed"])
        snapshots.append(dict(assessment=pin(observed),source=pin(group/"RESULT.json"),status=row["status"],
                              sample_count=len(records),box=row["actual_box"],accepted=fp["proposed"],retained=fp["retained"],
                              sensor=fp["linear_sampling"],selection_sha256=receipt["selection"]["photo_sha256"]))
        shape.append(stable(fp))
    fields=("sample_count","accepted","retained","selection_sha256","sensor","box")
    exact_pairs={k:snapshots[0][k]==snapshots[1][k] for k in fields}
    assert all(exact_pairs.values()),exact_pairs
    out=dict(legacy_comparison_only=True,reports=snapshots,exact_fields=exact_pairs,
             all_nonclock_footprint_fields_equal=shape[0]==shape[1])
    if which=="lee":
        assert log["native_unchanged"] and log["status"]=="trial_reverted"
        before=stage/"NATIVE_BEFORE.json"
        after=next(p for p in (stage/"AFTER_ACTUAL_REVERT.json",stage/"NATIVE_AFTER_REVERT.json") if p.is_file())
        assert read(before)["response"]==read(after)["response"]
        out.update(before=pin(before),after=pin(after),rollback_same=True)
    return out


if __name__=="__main__":
    start=perf_counter()
    result={k:evidence(k) for k in ("artec","lee")}
    for k,v in result.items():
        print(k,v["reports"][-1]["sample_count"],v["exact_fields"],v["all_nonclock_footprint_fields_equal"])
    save(FIX/sys.argv[1],dict(eligible_only_after_frozen_photo_outputs=True,subjects=result,script=pin(Path(__file__)),
                               wall_s=perf_counter()-start))
