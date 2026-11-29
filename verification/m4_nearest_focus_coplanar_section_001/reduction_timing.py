"""Time the installed bounded geometry reduction on five previously recorded wall components."""
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from types import SimpleNamespace
from hashlib import sha256
import sys
import json
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from certificate_recheck import walls,read
site=(ROOT/"install/candidate-site").resolve(strict=True)
sys.path.insert(0,str(site))
import human_eye_plugin.observation_focus as imp
assert Path(imp.__file__).resolve().is_relative_to(site)

def get_input(label):
    if label=="j7":
        s=ROOT/"slots/B"
        cap=read(s/"initial_capture.json")
        producer=read(s/"cases/j7/PRODUCER.json")
    else:
        repo=HERE if label[0]=="c" else HERE/("five_fan_diagnostic" if label=="d27" else "edge_diagnostic")
        cap=read(repo/"holdout_inputs"/(label+".json"))["capture"]
        producer=read(repo/"holdout_runs/B"/label/"PRODUCER.json")
    term=producer["stages"]["focus_view_direction_selection"]["channel_throat"]
    sought=cap["meshes"]
    anchor,=[m for m in sought if m["name"]=="Piece"]
    own=[p for p in term["paths"] if sought[p["object_index"]]["name"]=="Shell" and "section_reduction" in p]
    if not own:
        return None
    path,=own
    mesh=sought[path["object_index"]]
    near,far=path["near_vertex_indices"],path["far_vertex_indices"]
    rows=sorted(walls(mesh,near,far))
    arr=SimpleNamespace(vertices=np.asarray(mesh["vertices"]),faces=np.asarray(mesh["faces"]))
    used=np.unique(arr.faces[rows])
    centre=np.asarray(anchor["vertices"])[anchor["faces"][0]]
    centre=(centre/len(centre)).sum(axis=0)
    scale=np.max(np.abs(arr.vertices[used]-centre))
    heights=((arr.vertices-centre)/scale)@np.array(path["normal_world"])
    low,high=max(heights[near]),min(heights[far])
    groups=[]
    for height in np.unique(heights[used]):
        if low+1e-6<height<high-1e-6:
            if groups and height-groups[-1][0]<=1e-6:
                groups[-1].append(height)
            else:
                groups.append([height])
    expected=path["section_reduction"]
    assert len(groups)==expected["raw_station_count"]>12
    return (arr,rows,used,heights,groups,scale),expected

def main():
    cases=("j7","c22","c23","c24","d25","d26","d27")
    inputs={k:v for k in cases if (v:=get_input(k)) is not None}
    times={k:[] for k in inputs}
    for i in range(8):
        for k in (inputs if i%2==0 else reversed(inputs)):
            args,expected=inputs[k]
            calls=[]
            info,work={},{}
            start=perf_counter_ns()
            imp._reduce_channel_stations(*args,info,work,calls.append)
            ms=(perf_counter_ns()-start)/1e6
            actual=info["section_reduction"]
            assert expected["raw_station_count"]==actual["raw_station_count"] and expected["retained_station_count"]==actual["retained_station_count"]
            assert expected["state"]==actual["state"] and expected["removed_groups"]==actual["removed_groups"]
            assert expected["faces_scanned"]==actual["faces_scanned"] and expected["vertices_tested"]==actual["vertices_tested"]
            times[k].append(ms)
    result={k:{"elapsed_ms":row,"median_ms":median(row),"faces":inputs[k][1]["faces_scanned"],
               "tested_vertices":inputs[k][1]["vertices_tested"],"state":inputs[k][1]["state"]} for k,row in times.items()}
    with (HERE/"REDUCTION_TIMING.json").open("x",encoding="utf-8") as f:
        json.dump({"read_from_install":sha256(Path(imp.__file__).read_bytes()).hexdigest(),
                   "single_process_interleaved_forward_reverse":8,"captures_rasters_models":0,"cases":result},f,indent=2)
    print([(k,round(row["median_ms"],4)) for k,row in result.items()])

if __name__=="__main__":
    main()
