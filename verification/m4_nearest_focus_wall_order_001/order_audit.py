"""Compare actual delivered second frames and rerun ray/mesh checks on all blind inputs."""
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from INDEPENDENT_GEOMETRY import oriented_key, dump, INDEX, digest
PRIOR=ROOT.parent/"M4-NEAREST-FOCUS-SIDE-CHANNEL-001/review/admin"
sys.path.insert(0,str(PRIOR))
import recast_side as rays

def read(path):
    return json.loads(path.read_bytes())
def bind_arrays(frame,meshes):
    physical=[]
    for mesh in meshes:
        keys=[oriented_key(mesh["vertices"],tri) for tri in mesh["faces"]]
        assert len(keys)==len(set(keys))
        rank={k:i+len(physical) for i,k in enumerate(sorted(keys))}
        physical.extend(rank[k] for k in keys)
    with np.load(frame["arrays_path"],allow_pickle=False) as data:
        ids=data["triangle_ids"]
        assert ids.dtype.kind in "iu" and ids.min()>=-1 and ids.max()<len(physical)
        # The last element represents the original -1 background sentinel.
        canonical=np.array(physical+[-1],dtype=int)[ids]
        return {k:data[k] for k in ("color","depth","owners")}|{"physical_face":canonical,"target":(data["owners"]==0)&(ids==0)}
def compare(x,reference):
    curr,cm=x
    ref,rm=reference
    first=bind_arrays(curr,cm)
    second=bind_arrays(ref,rm)
    masks=first["target"],second["target"]
    together=np.isfinite(first["depth"])&np.isfinite(second["depth"])
    poses=curr["pose"],ref["pose"]
    return {"camera_matrices_equal":all(poses[0][k]==poses[1][k] for k in ("view_matrix","projection_matrix")),
            "eye_vector_max_error":float(np.max(np.abs(np.asarray(poses[0]["target_to_eye_unit"])-poses[1]["target_to_eye_unit"]))),
            "target_mask_changed_px":int(np.count_nonzero(masks[0]^masks[1])),
            "rgb_changed_px":int(np.count_nonzero(np.any(first["color"]!=second["color"],axis=2))),
            "same_png":Path(curr["image_path"]).read_bytes()==Path(ref["image_path"]).read_bytes(),
            "owner_changed_px":int(np.count_nonzero(first["owners"]!=second["owners"])),
            "remapped_source_changed_px":int(np.count_nonzero(first["physical_face"]!=second["physical_face"])),
            "depth_bits_changed_px":int(np.count_nonzero(first["depth"].view(np.uint64)!=second["depth"].view(np.uint64))),
            "max_finite_depth_error":float(np.max(np.abs(first["depth"][together]-second["depth"][together]))) if np.any(together) else None}
def run(arm):
    inputs=HERE/"holdout_inputs"
    assert digest((inputs/"INDEX.json").read_bytes())==INDEX
    pins=read(inputs/"INDEX.json")
    checks=read(HERE/("HOLDOUT_"+arm+".json"))
    groups=read(HERE/"FACE_EQUIVALENCE.json")
    rows={};pairs={}
    frames={}
    for name,pin in pins.items():
        data=read(inputs/(name+".json"))
        g,meshes,shell=rays.blind_geometry(data)
        prod=read(HERE/"holdout_runs"/arm/name/"PRODUCER.json")
        checked=checks[name]
        frame,=prod["frames"]
        frames[name]=(frame,meshes)
        rc=prod["facts"]["focus"]["sample"].get("sampled_pixel")
        rc=[rc["row"],rc["column"]] if rc is not None else None
        rows[name]=rays.audit(prod,g,meshes,shell,rc)
        rows[name].update(first_and_second_pixels=checked["source_pixels"],state=checked["status"])
        if rc:
            assert len(rows[name]["delivered_pixel_rim_crossings"])==pin["section_count"]
        side=rows[name]["side_stage"]
        if side and "box_checks" in side:
            assert side["box_checks"]<=4096 and side["box_vertices_scanned"]<=32768 and side["cell_triangle_checks"]<=512
            assert side["wall_sort_rows"]<=128 and side["box_skips"]<=side["box_checks"]
        if pin["open"]:
            cal=read(HERE/"holdout_runs"/"CAL"/name/"CALIBRATION.json")
            anchor=cal["sample"]["sampled_pixel"]
            crossings=rays.pixel_crossings(g,cal["frame"],[anchor["row"],anchor["column"]])
            assert len(crossings)==pin["section_count"]
            rows[name]["guided_validated_rims"]=len(crossings)
            rows[name]["guided_pixels"]=cal["sample"]["selected_surface_pixels"]
    for family,v in groups.items():
        names=sorted(v["encodings"],key=lambda n:int(n[1:]))
        base,=[n for n in names if pins[n]["storage"]=="original"]
        pairs[family]={n:compare(frames[n],frames[base]) for n in names if n!=base}
        for n in names:
            if n==base:continue
            first,other=(rows[k]["side_stage"] for k in (base,n))
            if first and other and first["paths"] and other["paths"]:
                counts=("wall_rows_admitted","box_checks","box_skips","cell_triangle_checks","proposed_directions")
                pairs[family][n]["wall_work"]={key:[first.get(key),other.get(key)] for key in counts}
    dump(HERE/(arm+"_ORDER_AUDIT.json"),{"geometry_groups":groups,"cases":rows,"compared_with_original":pairs})
    for family,rec in pairs.items():
        print(family,[(n,f["camera_matrices_equal"],f["target_mask_changed_px"],f["remapped_source_changed_px"]) for n,f in rec.items()])
if __name__=="__main__":
    arm,=sys.argv[1:]
    assert arm in ("A","B")
    run(arm)
