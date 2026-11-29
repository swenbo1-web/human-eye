"""Replay the bounded section analysis only, checked against each saved service result."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from types import SimpleNamespace
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=ROOT.parent/"M4-NEAREST-FOCUS-PLANAR-FAN-001"
sys.path.insert(0,str(ROOT.parent/"M4-NEAREST-FOCUS-COPLANAR-SECTION-001/review/admin"))
from certificate_recheck import walls,read
def inputs(arm,case):
    if case=="k24":
        slot=ROOT/"slots"/arm
        cap=read(slot/"initial_capture.json")
        prod=read(slot/"cases"/case/"PRODUCER.json")
    else:
        cap=read(HERE/"holdout_inputs"/(case+".json"))["capture"]
        prod=read(HERE/"holdout_runs"/arm/case/"PRODUCER.json")
    selected=prod["stages"]["focus_view_direction_selection"]["channel_throat"]
    meshes=cap["meshes"]
    path,=[p for p in selected["paths"] if meshes[p["object_index"]]["name"]=="Shell" and "section_reduction" in p]
    raw=meshes[path["object_index"]]
    mesh=SimpleNamespace(vertices=np.asarray(raw["vertices"]),faces=np.asarray(raw["faces"]))
    target,=[m for m in meshes if m["name"]=="Piece"]
    origin=(np.array(target["vertices"])[target["faces"][0]]/3).sum(axis=0)
    near,far=path["near_vertex_indices"],path["far_vertex_indices"]
    rows=sorted(walls(raw,near,far))
    used=np.unique(mesh.faces[rows])
    scale=np.max(np.abs(mesh.vertices[used]-origin))
    heights=((mesh.vertices-origin)/scale)@np.array(path["normal_world"])
    lo,hi=max(heights[near]),min(heights[far])
    groups=[]
    for h in np.unique(heights[used]):
        if lo+1e-6<h<hi-1e-6:
            if groups and h-groups[-1][0]<=1e-6:groups[-1].append(h)
            else:groups.append([h])
    assert len(groups)==path["section_reduction"]["raw_station_count"]>12
    return (mesh,rows,used,heights,groups,scale),path["section_reduction"]

def run(arm,block):
    site=(OLD if arm=="A" else ROOT)/"install"/"candidate-site"
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.observation_focus as installed
    assert Path(installed.__file__).resolve().is_relative_to(site)
    cases={k:inputs(arm,k) for k in ("k24","g12","g13","g22","g41")}
    result={k:[] for k in cases}
    for i in range(5):
        for k in (cases if i%2==0 else reversed(cases)):
            args,expected=cases[k]
            out,work,checks={},{},[]
            start=perf_counter_ns()
            installed._reduce_channel_stations(*args,out,work,checks.append)
            elapsed=(perf_counter_ns()-start)/1e6
            actual=out["section_reduction"]
            assert actual==expected,(arm,k,{q for q in actual if actual[q]!=expected.get(q)})
            result[k].append(elapsed)
    dst=HERE/("REDUCTION_"+arm+str(block)+".json")
    with dst.open("x",encoding="utf-8") as f:
        json.dump({"module_sha256":sha256(Path(installed.__file__).read_bytes()).hexdigest(),
                   "measure":"bounded exact section analysis, same current arrays and records",
                   "models_captures_rasters":0,"milliseconds":result},f,indent=2)
    print(arm,block,{k:round(float(np.median(ts)),3) for k,ts in result.items()})
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("arm",choices=("A","B"));cli.add_argument("block",type=int,choices=(0,1,2,3))
    opt=cli.parse_args();run(opt.arm,opt.block)
