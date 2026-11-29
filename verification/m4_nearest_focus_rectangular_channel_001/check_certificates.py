"""Verify every reported rectangular window directly against mesh topology and actual camera directions."""
from fractions import Fraction as F
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from source_patch_probe import HERE,ROOT,read,camera,walls,dot,sub
def vector(v):return tuple(map(F,v))
def audit(cap,producer,label):
    sel=producer["stages"].get("focus_view_direction_selection",{})
    rectangle=sel.get("rectangular_channel")
    if not rectangle:
        return {"state":"not_invoked","chosen":sel.get("chosen_candidate")}
    throat=sel["channel_throat"]["paths"]
    target,=[m for m in cap["meshes"] if m["name"]==label]
    tri=[vector(target["vertices"][i]) for i in target["faces"][0]]
    evidence=[]
    for j,r in enumerate(rectangle["paths"]):
        previous=throat[r["channel_path_index"]]
        assert previous["state"]=="section_limit" and r["object_index"]==previous["object_index"]
        mesh=cap["meshes"][r["object_index"]]
        near,far=previous["near_vertex_indices"],previous["far_vertex_indices"]
        face_set=walls(mesh,near,far)
        assert len(face_set)==len(r["wall_source_triangle_indices"]) and face_set==set(r["wall_source_triangle_indices"])
        row={"reason":r["state"],"physical_wall_rows":len(face_set),"asset":mesh["name"],"verified_cameras":[]}
        if "basis_world_exact" not in r:
            evidence.append(row);continue
        _,pred=camera(target,mesh,previous)
        basis=[vector(v) for v in r["basis_world_exact"]];o=vector(r["origin_world_m"])
        assert all(dot(b,m)==0 for i,b in enumerate(basis) for m in basis[:i])
        def coordinates(p,direction=False):
            d=p if direction else sub(p,o)
            return tuple(dot(d,b)/dot(b,b) for b in basis)
        ts=[coordinates(p) for p in tri]
        stations=r["stations"]
        ids=set()
        for k,station in enumerate(stations):
            vertices=station["source_vertex_indices"]
            pts=[coordinates(vector(mesh["vertices"][i])) for i in vertices]
            z=F(station["depth_exact"]);h=tuple(map(F,station["uv_bounds_exact"]))
            assert all(p[2]==z for p in pts) and set(p[:2] for p in pts)=={(x,y) for x in h[:2] for y in h[2:]}
            assert not ids.intersection(vertices)
            ids.update(vertices)
            if k:assert z>F(stations[k-1]["depth_exact"])
        assert ids=={i for j0 in face_set for i in mesh["faces"][j0]}
        assert set(stations[0]["source_vertex_indices"])==set(near)
        assert set(stations[-1]["source_vertex_indices"])==set(far)
        bounds=[tuple(map(F,z)) for z in r["whole_target_slope_bounds_exact"]]
        assert bounds==[tuple(map(F,z)) for z in pred["full_slope_intervals"]]
        assert len(stations)==pred["layers"] and r["target_layer_pairs_checked"]==3*len(stations)
        row.update(exact_reconstruction=pred["class_name"],source_area_fraction=pred["face_fraction"],
            layers=len(stations),true_internal_bends=r["true_internal_stations"])
        for name,record in rectangle["candidates"].items():
            if record["path_index"]!=j:continue
            actual=vector(sel["directions_world"][name])
            x,y,d=coordinates(actual,True);slopes=(x/d,y/d)
            assert d>0 and tuple(map(F,record["checked_camera_slopes_exact"]))==slopes
            assert all(lo<s<hi for s,(lo,hi) in zip(slopes,bounds))
            # Reproject all three source vertices through every section, including both mouths.
            smallest=None
            for t in ts:
                for st in stations:
                    z=F(st["depth_exact"]);h=tuple(map(F,st["uv_bounds_exact"]))
                    reach=[t[i]+(z-t[2])*slopes[i] for i in (0,1)]
                    margins=[reach[0]-h[0],h[1]-reach[0],reach[1]-h[2],h[3]-reach[1]]
                    assert min(margins)>0
                    m=min(margins);smallest=m if smallest is None else min(m,smallest)
            row["verified_cameras"].append({"name":name,"vertex_layer_checks":3*len(stations),
                "minimum_positive_margin_in_returned_basis":str(smallest),"votes":sel["votes"][name]})
        evidence.append(row)
    return {"state":rectangle["state"],"candidate_directions":rectangle["proposed_directions"],
            "sparse_grids":rectangle["probe_views"],"sparse_samples":rectangle["probe_samples"],
            "chosen":sel["chosen_candidate"],"proposal_ms":rectangle["proposal_ns"]/1e6,"probe_ms":rectangle["probe_ns"]/1e6,
            "paths":evidence}

def main():
    output={}
    for where in (HERE,HERE/"additional_occluder",HERE/"layer_limit"):
        for name in read(where/"holdout_inputs/INDEX.json"):
            data=read(where/"holdout_inputs"/(name+".json"))
            p=read(where/"holdout_runs/B"/name/"PRODUCER.json")
            output[name]=audit(data["capture"],p,"Piece")
    cap=read(ROOT/"slots/B/initial_capture.json")
    for request in read(ROOT/"preflight/fixture/REQUESTS.json"):
        label=request["label"]
        producer=read(ROOT/"slots/B/cases"/label/"PRODUCER.json")
        output["live_"+label]=audit(cap,producer,request["arguments"]["query"]["objects"][0]["name"])
    path=HERE/"CERTIFICATE_RECHECK.json"
    path.write_text(json.dumps(output,indent=2)+"\n",encoding="utf8")
    print([(k,r["state"],[p.get("layers") for p in r.get("paths",[])]) for k,r in output.items()])
if __name__=="__main__":main()
