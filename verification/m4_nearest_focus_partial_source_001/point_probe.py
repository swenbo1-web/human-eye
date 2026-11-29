"""Verify bounded source-directed pixel probes with exact first depths and independent opaque screens."""
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from subpatch_diagnostics import read,write,prepare,local_polygon,project_pixel,boundary
from partial_holdouts import g

def mul(matrix, p):
    return tuple(sum(F(a)*b for a,b in zip(row,p)) for row in matrix)

def signed(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def exact_nearest(capture,pose,row,col):
    # Test an individual pixel by exact 2D barycentrics before any owner map is read.
    # Depth extrema are interpolated over the original faces. Both windings are eligible.
    w,h=pose["size_px"]
    sample=(F(2*col+1,2),F(2*row+1,2))
    rows=[]
    enabled={v["host_id"]:v["visible_get"] for v in capture["display_snapshot"]["objects"]}
    offset=0
    for owner,mesh in enumerate(capture["meshes"]):
        if enabled[mesh["object_id"]]:
            points=[]
            for vertex in mesh["vertices"]:
                v=mul(pose["view_matrix"],(*map(F,vertex),F(1)))
                c=mul(pose["projection_matrix"],v)
                assert c[3]==1
                points.append(((1+c[0])*(w-1)/2,(1-c[1])*(h-1)/2,c[2],-v[2]))
            for i,face in enumerate(mesh["faces"]):
                a,b,c=(points[j] for j in face)
                full=signed(a,b,c)
                if full==0:continue
                weights=(signed(b,c,sample)/full,signed(c,a,sample)/full,signed(a,b,sample)/full)
                if min(weights)<0:continue
                ndc,z=[sum(k*p[d] for k,p in zip(weights,(a,b,c))) for d in (2,3)]
                if -1<=ndc<=1:
                    rows.append((z,owner,i,offset+i))
        offset+=len(mesh["faces"])
    rows.sort()
    return rows[0] if rows else None

def probes(data,truth,frame):
    d=[F(v) for v in truth["interior_direction_local"]]
    area,worlds=local_polygon(data,[q/d[2] for q in d[:2]],extra_anchors=True)
    results=[]
    for world in worlds:
        row,col=project_pixel(frame["pose"],world)
        win=exact_nearest(data["capture"],frame["pose"],row,col)
        assert win is not None
        z,owner,face,tri_id=win
        results.append(dict(row=row,col=col,object=owner,face=face,global_triangle=tri_id,
                            depth_m=float(z),target_hit=owner==0 and face==0))
    # The independent first-hit decision and depth must agree with the normal frame.
    with np.load(frame["arrays_path"],allow_pickle=False) as arrays:
        assert sha256(Path(frame["arrays_path"]).read_bytes()).hexdigest()==frame["arrays_sha256"]
        mask=(arrays["owners"]==0)&(arrays["triangle_ids"]==arrays["face_patch_offsets"][0])
        for q in results:
            rc=q["row"],q["col"]
            assert q["object"]==int(arrays["owners"][rc]) and q["global_triangle"]==int(arrays["triangle_ids"][rc])
            assert np.isclose(q["depth_m"],arrays["depth"][rc],rtol=0,atol=2.e-11)
    return dict(area_fraction=str(area),count=len(results),center_hits=results[0]["target_hit"],
                hits=sum(q["target_hit"] for q in results),source_pixels=int(mask.sum()),probes=results)

def screen(original,truth,kind):
    data=deepcopy(original);cap=data["capture"];rotation=data["rotation"];origin=data["origin"]
    near=[[F(x) for x in p] for p in data["sections"][0]["local_ring_xyz"]]
    assert len({p[2] for p in near})==1
    if kind=="visible_narrow_strip":
        d=[F(v) for v in truth["interior_direction_local"]]
        _,center=local_polygon(data,[v/d[2] for v in d[:2]])
        delta=[v-F(x) for v,x in zip(center,origin)]
        u0=sum(F(rotation[i][0])*v for i,v in enumerate(delta))
        near_z=near[0][2]
        x=u0+near_z*d[0]/d[2]
        bottom,top=min(p[1] for p in near),max(p[1] for p in near)
        half=F(1,2048)
        near=[(x-half,bottom,near_z),(x+half,bottom,near_z),(x+half,top,near_z),(x-half,top,near_z)]
    def world(p):return [float(F(base)+sum(F(a)*b for a,b in zip(row,p))) for base,row in zip(origin,rotation)]
    obj={"object_id":"D","name":"Screen","vertices":[world(p) for p in near],"faces":[[0,1,2],[0,2,3]]}
    cap["meshes"].append(obj)
    sig=sha256(g.canonical(cap["meshes"])).hexdigest()
    cap["revision"]="offline:"+sig;cap["host_identity"]["document_epoch"]=sig
    cap["capture_state"]["instance_id"]="capt-"+sig[:16]
    cap["host_identity"]["object_instances"]["D"]="4"
    display=cap["display_snapshot"];del display["sha256"]
    display["objects"].append({"host_id":"D","instance_id":"4","visible_get":kind!="hidden_screen"})
    display["sha256"]=sha256(g.canonical(display)).hexdigest()
    return data

def draw(data,base):
    from human_eye_plugin.source_region import _region_image_store,_capture_region_frame
    from human_eye_plugin.attention_raster import select_sparse_attention_view
    p,display=prepare(data,data["clear_direction_world"])
    cams=[c for c in p.cameras["views"] if c["name"]=="PATCH_CHECK"]
    _,votes=select_sparse_attention_view(p.meshes,cams,object_mask=display["participation_mask"],
        object_index=p.object_index,source_triangle_indices=p.source_triangle_indices,check_budget=lambda _:None)
    work={k:0 for k in ("raster_attempts","raster_completed","PNG_bytes","NPZ_bytes","array_payload_bytes",
                        "local_verified_images","temporary_encoded_archive_bytes","frame_array_decodes","fresh_payload_reuses")}
    p.images=_region_image_store(p,base,display)
    frame,_=_capture_region_frame(p,"PATCH_CHECK",None,display,work,{},None,lambda _:None,
                                  sampled_pixel=True,primary_source_triangle_index=0)
    assert work["raster_completed"]==1
    write(base/"FRAME.json",frame)
    return frame,votes["PATCH_CHECK"]

def main(site):
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.attention_raster as prod
    assert Path(prod.__file__).resolve().is_relative_to(site.resolve())
    truth=read(HERE/"EXACT_WINDOWS.json");out={}
    for key,v in truth.items():
        f=HERE/"calibration"/key/"FRAME.json"
        if not f.exists():continue
        data=read(HERE/"holdout_inputs"/(key+".json"))
        out[key]=probes(data,v,read(f))
    key="p34";original=read(HERE/"holdout_inputs"/(key+".json"))
    for kind in ("hidden_screen","visible_screen","visible_narrow_strip"):
        base=HERE/"single_ray_controls"/kind
        base.mkdir(parents=True,exist_ok=False)
        data=screen(original,truth[key],kind)
        write(base/"INPUT.json",data)
        frame,votes=draw(data,base)
        rec=probes(data,truth[key],frame)
        out[kind]=dict(grid_votes=votes,frame_sha256=frame["image_sha256"],**rec)
    assert out["hidden_screen"]["source_pixels"]==out[key]["source_pixels"]
    assert out["visible_screen"]["source_pixels"]==out["visible_screen"]["hits"]==0
    assert not out["visible_narrow_strip"]["center_hits"] and out["visible_narrow_strip"]["source_pixels"]>0
    write(HERE/"EXACT_PIXEL_PROBES.json",out)
    print([(k,x["source_pixels"],x["center_hits"],x["hits"],x["count"]) for k,x in out.items()])

if __name__=="__main__":main(Path(sys.argv[1]))
