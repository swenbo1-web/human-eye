"""Compare native evidence at identical camera poses across the two Blender installations."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def read(p):return json.loads(p.read_bytes())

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
    first=[r for r in between if r["frame"]==1]
    assert first and all(r["same_pose"] and r["same_png"] for r in first)
    for case in ("VISIBLE","SEALED"):
        assert all(r["same_pose"] and r["same_png"] for r in between if r["case"]==case)
    result={"same_fixture_across_products":between}
    path=HERE/"FRAME_COMPARISON.json"
    if path.exists():assert read(path)==result
    else:
        with path.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print([(v["case"],v["frame"],v["same_png"]) for v in between])

if __name__=="__main__": main()
