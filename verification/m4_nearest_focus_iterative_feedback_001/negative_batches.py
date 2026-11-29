"""Tamper with one field at a time in an unchanged, previously successful camera trace."""
from copy import deepcopy
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from independent_inputs import read,write,ROOT
from batch_review import check_batches
from numerical_boundaries import check_rays
from probe_review import geometry

def edits(product):
    st=product["stages"]["focus_view_direction_selection"]["rectangular_channel"]["localized_probe"]
    f=st["foreground_feedback"];one=f["batches"][0];cam=one["candidate"];event=f["candidates"][cam]
    seed=event["seed_samples"][0]
    later=f["batches"][1]
    alternative=next(k for k in f["candidates"] if k!=later["candidate"])
    cross=next(v for d in f["candidates"].values() for v in d["sources"] if v.get("excluded_spans") and float_fraction(v["min_depth_gap_m_exact"])<0)
    # The broader polygon is plausible for a true blocker that also passes behind the target.
    source=next(v for v in event["sources"] if v.get("excluded_spans"))
    sample=st["candidates"][cam]["samples"][0]
    trace=st["candidates"][cam]
    yield "capture_revision",f["binding"],"scene_revision","different-capture"
    yield "display_generation",f["binding"],"display_identity","other-generation"
    yield "host_geometry_binding",f["binding"],"binding_sha256","0"*64
    yield "seed_future",seed,"sample_index",one["sample_range"][1]+1
    yield "seed_other_batch",seed,"batch_index",later["batch_index"]
    yield "seed_depth",seed,"depth_m",seed["depth_m"]+.01
    yield "cross_camera_range",later,"candidate",alternative
    yield "global_budget",one,"total_samples",65
    yield "oversize_batch",one,"sample_range",[0,9]
    yield "false_hits",one,"hits_in_batch",one["hits_in_batch"]+1
    yield "batch_remaining",one,"available_after_update",one["available_after_update"]+1
    yield "premature_exclusion",source,"batch_index",later["batch_index"]
    yield "expanded_crossing",cross,"excluded_xy_px_exact",cross["overlap_xy_px_exact"]
    yield "depth_guard_zero",cross,"depth_guard_m_exact","0"
    yield "crossing_gap_changed",cross,"excluded_min_depth_gap_m_exact","0"
    yield "drop_actual_excluded_pixel",source,"excluded_spans",source["excluded_spans"][1:]
    yield "pose_threshold_pooled",st,"selected_candidate",next(k for k in st["candidates"] if k!=st["selected_candidate"])
    yield "sampled_source",sample,"owner_source_triangle_index",987654
    yield "sampled_depth",sample,"depth_m",1000.0
    yield "camera_source_range",trace,"hits",trace["hits"]+2

def float_fraction(x):
    from fractions import Fraction
    return float(Fraction(x))

def test(prod,cap,data):
    obj=prod["facts"]["focus"]["object"];target=obj["object_index"];name=obj["object_name"]
    row=prod["facts"]["focus"]["primary_source_triangle_index"]
    _,tri,rims=geometry(data,cap,name,row)
    def valid(p,k):
        if k in ("pose_threshold_pooled","sampled_source","sampled_depth","camera_source_range"):
            return check_rays(p,cap,name,row,tri,rims)
        return check_batches(p,cap,target,row)
    valid(prod,"before");valid(prod,"sampled_depth")
    expected=[k for k,*rest in edits(prod)];assert len(expected)==len(set(expected))
    outcomes=[]
    for n,name_ in enumerate(expected):
        clone=deepcopy(prod);key,container,field,bad=list(edits(clone))[n]
        assert key==name_ and container[field]!=bad
        container[field]=bad
        try:valid(clone,key)
        except AssertionError as exc:outcomes.append(dict(rejected=key,error=type(exc).__name__))
        else:raise ValueError("mutation was accepted: "+key)
    assert len(outcomes)==len(expected)
    return outcomes

if __name__=="__main__":
    if sys.argv[1]=="development":
        d=ROOT/"preflight/iterative_feedback_product_controls/archived_a12/B"
        output=test(read(d/"ARCHIVE/PRODUCER.json"),read(d/"CAPTURE.json"),read(ROOT/"preflight/fixture/sealed_holdout/a12.json"))
        print(len(output))
    else:
        from live_independent import active_capture
        d=ROOT/"slots/B"
        output=test(read(d/"cases/a12/PRODUCER.json"),active_capture(d,"a12"),read(ROOT/"preflight/fixture/sealed_holdout/a12.json"))
        write(HERE/"INDEPENDENT_NEGATIVE.json",output);print(len(output))
