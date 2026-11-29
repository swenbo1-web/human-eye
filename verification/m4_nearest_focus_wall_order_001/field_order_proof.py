"""Bind both live wall orderings to the same geometry under translation and compare their frames."""
from pathlib import Path
import sys
import json
import numpy as np
from collections import Counter

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from field_geometry import native_geometry
sys.path.insert(0,str(ROOT.parent/"M4-NEAREST-FOCUS-SIDE-CHANNEL-001/review/admin"))
import recast_side as ray
def read(path):
    return json.loads(path.read_bytes())
def pose_compare(left,right):
    a,b=(f["pose"] for f in (left,right))
    return {k:float(np.max(np.abs(np.asarray(a[k])-b[k]))) for k in ("view_matrix","projection_matrix","target_to_eye_unit")}
def mask(frame, target, meshes):
    index,=[i for i,m in enumerate(meshes) if m["name"]==target]
    start=sum(len(m["faces"]) for m in meshes[:index])
    with np.load(frame["arrays_path"],allow_pickle=False) as data:
        return ((data["owners"]==index)&(data["triangle_ids"]==start)), data["depth"]
def multi_housing_rays(prod, focus, meshes, by_shell, rc):
    frame,=prod["frames"]
    stage=prod["stages"].get("focus_view_direction_selection",{})
    side=stage.get("side_channel")
    primary_shell=focus["target"].replace("Piece","Shell")
    out={"chosen":stage.get("chosen_candidate","SCENE"),"delivered_pixel":rc,
         "delivered_pixel_rim_crossings":ray.pixel_crossings(focus,frame,rc),
         "actual_eye":ray.trace(ray.vec(frame["pose"]["target_to_eye_unit"]),focus,primary_shell),"side_stage":None}
    if not side:return out
    assert side["cell_triangle_checks"]<=512 and side["wall_rows_admitted"]<=128
    summary={k:v for k,v in side.items() if k not in ("paths","candidates")}
    summary["paths"]=[]
    summary["candidates"]={}
    for path in side["paths"]:
        wall=meshes[path["object_index"]]
        geom=by_shell[wall["name"]]
        source_nodes={i for sec in geom["sections"] for i in sec["source_ids"]}
        rows={i for i,f in enumerate(wall["faces"]) if all(v in source_nodes for v in f)}
        assert rows==set(path["wall_source_triangle_indices"])
        edges=Counter(tuple(sorted(pair)) for i in rows for pair in ray.cyclic(wall["faces"][i]))
        mouths={tuple(sorted(pair)) for sec in (geom["sections"][0],geom["sections"][-1]) for pair in ray.cyclic(sec["source_ids"])}
        assert {e for e,n in edges.items() if n==1}==mouths and max(edges.values())==2
        summary["paths"].append(dict(path,resolved_current_housing=wall["name"]))
    per_path=Counter()
    for name,c in side["candidates"].items():
        d=np.asarray(stage["directions_world"][name])
        chord=np.asarray(c["far_point_world_m"])-c["near_point_world_m"]
        np.testing.assert_allclose(chord/np.linalg.norm(chord),d,atol=1e-8,rtol=0)
        producer_shell=meshes[c["object_index"]]["name"]
        path=side["paths"][c["path_index"]]
        assert path["object_index"]==c["object_index"]
        physical=ray.trace(ray.vec(d),focus,producer_shell)
        admitted=set(path["wall_source_triangle_indices"])
        same_strip=[idx for obj,idx in physical["centre_blockers"] if obj==producer_shell and idx in admitted]
        assert not same_strip
        physical["clear_of_admitted_strip"]=True
        if producer_shell==primary_shell and rc is not None:
            assert physical["centre_clear_of_channel"]
        per_path[c["path_index"]]+=1
        summary["candidates"][name]=dict(physical,resolved_current_housing=producer_shell,sparse_votes=stage["votes"][name])
    assert all(n<=4 for n in per_path.values())
    out["side_stage"]=summary
    return out

def run():
    geo=native_geometry()
    cases=("s3","s3_REVERSED","k5")
    out={}
    for arm in ("A","B"):
        slot=ROOT/"slots"/arm
        meshes=read(slot/"initial_capture.json")["meshes"]
        byname={m["name"]:m for m in meshes}
        summary=read(HERE/(arm+"_RAW_CHECK.json"))
        products={k:read(slot/"cases"/k/"PRODUCER.json") for k in cases}
        shell,other=(byname[name] for name in ("Shell","Shell Reversed"))
        assert shell["faces"]==other["faces"][::-1]
        delta=np.asarray(other["vertices"][0])-shell["vertices"][0]
        np.testing.assert_array_equal(np.asarray(shell["vertices"])+delta,other["vertices"])
        for left,right in (("Piece","Piece Reversed"),("Reference","Reference Reversed")):
            assert byname[left]["faces"]==byname[right]["faces"]
            np.testing.assert_array_equal(np.asarray(byname[left]["vertices"])+delta,byname[right]["vertices"])
        trail={}
        for k,p in products.items():
            g=geo[k]
            trail[k]=multi_housing_rays(p,g,meshes,{geo[n]["target"].replace("Piece","Shell"):geo[n] for n in cases},summary[k]["published"]["public_pixel"])
        frames=[p["frames"][0] for p in (products["s3"],products["s3_REVERSED"])]
        a,b=[f["pose"] for f in frames]
        normalize=np.eye(4);normalize[:3,3]=delta
        counts=[mask(f,geo[k]["target"],meshes) for k,f in zip(cases,frames)]
        common=counts[0][0]&counts[1][0]
        matrix_error=float(np.max(abs(np.asarray(b["view_matrix"])@normalize-a["view_matrix"])))
        max_depth=float(np.max(abs(counts[0][1][common]-counts[1][1][common]))) if np.any(common) else None
        cmp={"scene_translation_m":delta.tolist(),"mapped_view_max_error":matrix_error,
             "projection_max_error":float(np.max(abs(np.asarray(a["projection_matrix"])-b["projection_matrix"]))),
             "target_eye_max_error":float(np.max(abs(np.asarray(a["target_to_eye_unit"])-b["target_to_eye_unit"]))),
             "actual_reversed_shell_rows":len(shell["faces"]),
             "target_mask_changed_pixels":int(np.count_nonzero(counts[0][0]^counts[1][0])),
             "common_target_pixels":int(np.count_nonzero(common)),"maximum_depth_difference_on_common_target_m":max_depth}
        first,second=(trail[k]["side_stage"] for k in cases[:2])
        if first and second:
            order=[]
            for stage in (first,second):
                if stage["paths"]:order.append(stage["paths"][0].get("wall_processing_source_triangle_indices",[]))
            if len(order)==2 and all(order):
                remapped=[len(other["faces"])-1-i for i in order[1]]
                cmp["processed_current_rows_identical_after_remap"]=order[0]==remapped
                assert set(remapped)==set(order[0])
        out[arm]={"cases":trail,"reversed_geometry_and_frame":cmp}
    # Same-arm translations can have different object IDs and geometry elsewhere in the frame.
    # Exact arm-to-arm equality is appropriate only for the same case, scene and pose.
    comparison=[]
    for label in read(HERE/"A_RAW_CHECK.json"):
        fs=[[r["frame"] for r in read(ROOT/"slots"/arm/"cases"/label/"FRAMES.json")] for arm in ("A","B")]
        for i,(a,b) in enumerate(zip(*fs),1):
            diff=pose_compare(a,b)
            rec={"label":label,"frame":i,"pose_delta":diff}
            if max(diff.values())==0:
                assert Path(a["image_path"]).read_bytes()==Path(b["image_path"]).read_bytes()
                with np.load(a["arrays_path"],allow_pickle=False) as aa, np.load(b["arrays_path"],allow_pickle=False) as bb:
                    for key in ("depth","color","owners","triangle_ids"):
                        assert aa[key].dtype==bb[key].dtype and aa[key].shape==bb[key].shape and aa[key].tobytes()==bb[key].tobytes()
                rec["same_original_png_and_pixel_planes"]=True
            comparison.append(rec)
    out["between_arms"]=comparison
    with (HERE/"FORMAL_CURRENT_RAYS.json").open("x",encoding="utf-8",newline="\n") as f:
        json.dump(out,f,indent=2,allow_nan=False);f.write("\n")
    print({a:out[a]["reversed_geometry_and_frame"] for a in ("A","B")})
if __name__=="__main__":
    run()
