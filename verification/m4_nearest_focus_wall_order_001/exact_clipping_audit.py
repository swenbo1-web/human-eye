"""Reproduce the admitted clipping counts from an emitted rim and current source geometry."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PRIOR=ROOT.parent/"M4-NEAREST-FOCUS-SIDE-CHANNEL-001/review/admin"
sys.path.insert(0,str(PRIOR))
from INDEPENDENT_ORACLE import load_kernel
from INDEPENDENT_ORDER_PROBE import sweep
from INDEPENDENT_ORACLE import KERNEL_SHA

def read(path):
    return json.loads(path.read_bytes())
def rational(x):
    return tuple(Fraction(float(v)) for v in x)
def analyze(kernel, meshes, product, target):
    stage=product["stages"].get("focus_view_direction_selection",{})
    side=stage.get("side_channel",{})
    if not side:
        return {"pipeline":stage.get("chosen_candidate","first_frame"), "ran_side_channel":False}
    assert side["box_checks"]<=4096 and side["cell_triangle_checks"]<=512 and side["box_vertices_scanned"]<=32768
    target_mesh,=[m for m in meshes if m["name"]==target]
    face=target_mesh["faces"][0]
    pts=np.array([target_mesh["vertices"][i] for i in face])
    centre=rational((pts/3).sum(axis=0))
    checks=[]
    for path in side["paths"]:
        order=path["wall_processing_source_triangle_indices"]
        if not order:
            checks.append({"path_state":path["state"],"sorted_walls":0})
            continue
        throat=stage["channel_throat"]["paths"][path["channel_path_index"]]
        m=meshes[path["object_index"]]
        coords=np.asarray(m["vertices"])
        near,far=(coords[throat[key]] for key in ("near_vertex_indices","far_vertex_indices"))
        axis_indices=[i for i in range(3) if np.ptp(near[:,i])==np.ptp(far[:,i])==0 and near[0,i]!=far[0,i]]
        axis_index,=axis_indices
        n=np.eye(3)[axis_index]*np.sign(far[0,axis_index]-near[0,axis_index])
        assert np.isclose(abs(np.dot(n,throat["normal_world"])),1)
        edge=near[1]-near[0]
        u=edge/np.linalg.norm(edge)
        v=np.cross(n,u)
        u,v,n=map(rational,(u,v,n))
        dual=[kernel.cross(*axes) for axes in ((v,n),(n,u),(u,v))]
        def uv(world):
            vec=kernel.sub(rational(world),centre)
            a,b,z=(kernel.dot(vec,d) for d in dual)
            assert z>0
            return (a/z,b/z)
        a,b=(kernel.ccw([uv(x) for x in ring]) for ring in (near,far))
        common=kernel.clip(a,b)
        assert kernel.area2(common)>0
        wall_keys=[]
        walls=[]
        for row in order:
            ring=[uv(coords[i]) for i in m["faces"][row]]
            wall_keys.append(tuple(sorted(ring)))
            if kernel.area2(ring):
                ring=kernel.ccw(ring)
                start=ring.index(min(ring))
                walls.append(ring[start:]+ring[:start])
        assert wall_keys==sorted(wall_keys)
        assert set(order)==set(path["wall_source_triangle_indices"]) and len(order)==len(set(order))
        raw,unfiltered=sweep(kernel,common,walls,False)
        filtered,counts=sweep(kernel,common,walls,True)
        assert raw==filtered and unfiltered["open_angular_area_exact"]==counts["open_angular_area_exact"]
        tracked={"total_cell_wall_pairs":path["box_checks"],"strictly_disjoint_boxes":path["box_skips"],
                 "exact_polygon_subtractions":path["cell_triangle_checks"],"final_pieces":path["final_blocks"]}
        match=all(counts[field]==val for field,val in tracked.items())
        done=path["state"] in ("open_blocks","no_open_block")
        if done:
            assert match,(target,counts,tracked)
        assert counts["total_cell_wall_pairs"]==counts["strictly_disjoint_boxes"]+counts["exact_polygon_subtractions"]
        checks.append({"path_state":path["state"],"sorted_walls":len(order),"camera_plane_rim_first_edge":list(map(float,u)),
                       "unbounded_independent":counts,"matches_completed_search":match,"measured":tracked})
    return {"ran_side_channel":True,"state":side["state"],"paths":checks}

def run():
    kernel=load_kernel(ROOT.parent/"M4-NEAREST-FOCUS-OBLIQUE-CHANNEL-001/public/INDEPENDENT_WALL_PROBE.py")
    report={"blind":{},"Blender":{}}
    for name in read(HERE/"holdout_inputs/INDEX.json"):
        data=read(HERE/"holdout_inputs"/(name+".json"))
        prod=read(HERE/"holdout_runs/B"/name/"PRODUCER.json")
        report["blind"][name]=analyze(kernel,data["capture"]["meshes"],prod,"Piece")
    slot=ROOT/"slots/B"
    scene=read(slot/"initial_capture.json")
    args=read(ROOT/"preflight/fixture/REQUESTS.json")
    for q in args:
        label=q["label"]
        prod=read(slot/"cases"/label/"PRODUCER.json")
        if not prod["work"]["raster_attempts"]:
            continue
        target=q["arguments"]["query"]["objects"][0]["name"]
        report["Blender"][label]=analyze(kernel,scene["meshes"],prod,target)
    with (HERE/"EXACT_CLIPPING_AUDIT.json").open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
        stream.write("\n")
    for who,cases in report.items():
        print(who,[(name,[(p["state"] if "state" in p else p["path_state"],p.get("matches_completed_search")) for p in case.get("paths",[])]) for name,case in cases.items()])
if __name__=="__main__":
    run()
