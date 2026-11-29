"""Measure sorting, conservative boxes and polygon subtraction on captured production function inputs."""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
RUNS=ROOT.parent
sys.path.insert(0,str(HERE))
import blind_replay as bridge

def read(path):
    return json.loads(path.read_bytes())
def digest_cells(blocks):
    return sha256(repr(blocks).encode("ascii")).hexdigest()
def run(arm):
    install=(ROOT if arm=="B" else RUNS/"M4-NEAREST-FOCUS-SIDE-CHANNEL-001")/"install/candidate-site"
    module=bridge.bind_install(install)
    real=module._side_channel_blocks
    functions={"subtract_wall":"_side_channel_subtract"}
    if arm=="B":
        functions.update(box_build="_side_channel_box",box_compare="_side_channel_disjoint_boxes")
    actual={key:getattr(module,fn) for key,fn in functions.items()}
    base=HERE/"clipping_times"/arm
    base.mkdir(parents=True,exist_ok=False)
    scene=read(ROOT/"slots"/arm/"initial_capture.json")
    requests={x["label"]:x["arguments"] for x in read(ROOT/"preflight/fixture/REQUESTS.json")}
    result={}
    for label in ("s3","s3_REVERSED"):
        dest=base/label;dest.mkdir()
        snapshots=[]
        def capture_input(*args):
            prefix=args[:-3]
            initial=deepcopy(args[-3:-1])
            rec={"prefix":prefix,"initial":initial}
            snapshots.append(rec)
            try:
                output=real(*args)
            except module._SideChannelLimit as exc:
                rec["result"]=str(exc)
                raise
            rec["result"]=digest_cells(output[0])
            return output
        module._side_channel_blocks=capture_input
        data={"id":label,"capture":scene,"arguments":requests[label]}
        try:
            bridge.old.runner.service_run(data,dest)
        finally:
            module._side_channel_blocks=real
        snap,=snapshots
        fresh=read(dest/"PRODUCER.json")
        formal=read(ROOT/"slots"/arm/"cases"/label/"PRODUCER.json")
        clocks=fresh["stages"]["focus_view_direction_selection"]["side_channel"]
        field=formal["stages"]["focus_view_direction_selection"]["side_channel"]
        for key in ("state","cell_triangle_checks","box_checks","box_skips","wall_sort_rows"):
            assert clocks.get(key)==field.get(key)
        assert len(fresh["constructed_frames"])==len(formal["constructed_frames"])==2
        assert fresh["facts"]["focus"]["sample"]["selected_surface_pixels"]==formal["facts"]["focus"]["sample"]["selected_surface_pixels"]
        samples=[]
        for i in range(12):
            instrumented=i%4 in (1,2)
            elapsed=defaultdict(int)
            calls=defaultdict(int)
            sort_begin=[0]
            def budget(stage):
                if stage=="focus_before_side_channel_wall_order":
                    sort_begin[0]=perf_counter_ns()
                if stage=="focus_after_side_channel_wall_order":
                    elapsed["sort"]+=perf_counter_ns()-sort_begin[0]
                    calls["sort"]+=1
            def wrap(fn,key):
                def measure(*args):
                    start=perf_counter_ns()
                    try:
                        return fn(*args)
                    finally:
                        elapsed[key]+=perf_counter_ns()-start
                        calls[key]+=1
                return measure
            path,stats=deepcopy(snap["initial"])
            if instrumented:
                for key,fn in functions.items():
                    setattr(module,fn,wrap(actual[key],key))
            try:
                start=perf_counter_ns()
                try:
                    value=real(*snap["prefix"],path,stats,budget if instrumented else lambda name:None)
                    end=perf_counter_ns()
                    identity=digest_cells(value[0])
                except module._SideChannelLimit as exc:
                    end=perf_counter_ns()
                    identity=str(exc)
                assert identity==snap["result"]
            finally:
                for key,fn in functions.items():setattr(module,fn,actual[key])
            assert stats["cell_triangle_checks"]==clocks["cell_triangle_checks"]
            if instrumented:
                assert calls["subtract_wall"]==stats["cell_triangle_checks"]
                if arm=="B":assert calls["box_compare"]==stats["box_checks"] and calls["sort"]==1
            samples.append({"instrumented":instrumented,"total_ns":end-start,"groups_ns":dict(elapsed),"calls":dict(calls)})
        observed=[s for s in samples if s["instrumented"]]
        med={k:median(s["groups_ns"][k] for s in observed)/1e6 for k in observed[0]["groups_ns"]}
        result[label]={"offline_source_pixels":fresh["facts"]["focus"]["sample"]["selected_surface_pixels"],"samples":samples,
                       "phase_medians_ms":med,"ungrouped_total_median_ms":median(s["total_ns"] for s in samples if not s["instrumented"])/1e6,
                       "instrumented_total_median_ms":median(s["total_ns"] for s in observed)/1e6}
    with (HERE/("CLIP_TIMING_"+arm+".json")).open("x",encoding="utf-8",newline="\n") as f:
        json.dump(result,f,indent=2);f.write("\n")
    print(arm,{label:(r["phase_medians_ms"],r["ungrouped_total_median_ms"]) for label,r in result.items()})
if __name__=="__main__":
    arm,=sys.argv[1:]
    assert arm in ("A","B")
    run(arm)
