"""Compare masks and depth planes across the two Blender installations and the two meshes."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def read(p):return json.loads(p.read_bytes())

def mask(slot,label,frame):
    request=next(x for x in read(ROOT/"preflight/fixture/REQUESTS.json") if x["label"]==label)
    tgt=request["arguments"]["query"]["objects"][0]["name"]
    row,=[r for r in frame["image_scope"]["objects"] if r["object_name"]==tgt]
    owner=row["object_index"]
    with np.load(frame["arrays_path"],allow_pickle=False) as a:
        surface=(a["owners"]==owner)&(a["triangle_ids"]==a["face_patch_offsets"][owner])
        return surface.copy(),a["depth"].copy()

def common_arrays(f1,f2):
    keys=("color","owners","depth","triangle_ids")
    with np.load(f1["arrays_path"],allow_pickle=False) as a,np.load(f2["arrays_path"],allow_pickle=False) as b:
        return {k:a[k].shape==b[k].shape and a[k].dtype==b[k].dtype and a[k].tobytes()==b[k].tobytes() for k in keys}

def main():
    rows={a:read(HERE/(a+"_RAW_CHECK.json")) for a in ("A","B")}
    between=[]
    for case in rows["A"]:
        folders=[ROOT/"slots"/arm/"cases"/case for arm in rows]
        frames=[[r["frame"] for r in read(folder/"FRAMES.json")] for folder in folders]
        assert len(frames[0])==len(frames[1])
        for i,(f1,f2) in enumerate(zip(*frames),1):
            equal_pose=all(f1["pose"][k]==f2["pose"][k] for k in ("projection_matrix","view_matrix","target_to_eye_unit"))
            png=Path(f1["image_path"]).read_bytes()==Path(f2["image_path"]).read_bytes()
            arrays=common_arrays(f1,f2)
            if equal_pose:
                assert png and all(arrays.values())
            between.append({"case":case,"frame":i,"same_pose":equal_pose,"same_png":png,"arrays":arrays})
    same_geometry={}
    for arm in rows:
        slot=ROOT/"slots"/arm
        labels=("u61","k24")
        f1,f2=[read(slot/"cases"/label/"PRODUCER.json")["frames"][0] for label in labels]
        u,p=mask(slot,labels[0],f1)
        v,q=mask(slot,labels[1],f2)
        common=u&v
        mismatch=int(np.count_nonzero(u!=v))
        eye_delta=np.asarray(f1["pose"]["target_to_eye_unit"])-f2["pose"]["target_to_eye_unit"]
        same_geometry[arm]={"u61_pixels":int(u.sum()),"k24_pixels":int(v.sum()),"different_target_mask_pixels":mismatch,
                        "common_pixels":int(common.sum()),"max_view_direction_delta":float(np.max(np.abs(eye_delta)))}
        if common.any():
            diff=p[common]-q[common]
            same_geometry[arm]["median_depth_offset_m"]=float(np.median(diff))
            same_geometry[arm]["max_residual_after_median_offset_m"]=float(np.max(np.abs(diff-np.median(diff))))
    path=HERE/"FRAME_COMPARISON.json"
    result=dict(same_fixture_across_products=between,u61_k24_published_within_install=same_geometry)
    if path.exists():
        assert read(path)==result
    else:
        with path.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2)
    print(sum(r["same_pose"] for r in between),len(between),same_geometry)

if __name__=="__main__":
    main()
