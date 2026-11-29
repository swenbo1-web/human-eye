"""Measure localized and uniform probe positions using the shipped projection, clipping and depth kernels."""
from fractions import Fraction as F
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from subpatch_diagnostics import read,write,local_polygon,project_pixel,prepare

def choose_positions(data,truth,pose,limit=64):
    d=list(map(F,truth["interior_direction_local"]))
    _,pts=local_polygon(data,[v/d[2] for v in d[:2]],extra_anchors=True)
    anchors=[project_pixel(pose,p) for p in pts]
    out={};w,h=pose["size_px"]
    for radius in range(max(w,h)):
        for dr in range(-radius,radius+1):
            for dc in range(-radius,radius+1):
                if max(abs(dr),abs(dc))!=radius:continue
                for r,c in anchors:
                    rc=(r+dr,c+dc)
                    if 0<=rc[0]<h and 0<=rc[1]<w:
                        out.setdefault(rc,None)
                        if len(out)==limit:return list(out)
    raise ValueError("Not enough pixels")

def local_owners(prepared,visible,pose,rc):
    from human_eye_plugin.attention_raster import _clip_polygon,_sparse_depths,_project_attention_mesh
    r,c=np.array(rc).T;x=c+.5;y=r+.5
    nearest=np.full(len(rc),np.inf)
    winners=np.full(len(rc),-1,dtype=np.int32)
    size=pose["size_px"][0]
    view,proj=(np.asarray(pose[n]) for n in ("view_matrix","projection_matrix"))
    offset=0
    for i,mesh in enumerate(prepared.meshes):
        if visible[i]:
            pts,code=_project_attention_mesh(mesh,view,proj)
            screen=np.c_[(pts[:,0]+1)*(size-1)/2,(1-pts[:,1])*(size-1)/2]
            for start in range(0,len(mesh.faces),64):
                faces=mesh.faces[start:start+64]
                xyz=screen[faces]
                lo=xyz.min(axis=1)-1;hi=xyz.max(axis=1)+1
                accept=np.bitwise_and.reduce(code[faces],axis=1)==0
                accept &= ((lo[:,0]<=x.max()) & (hi[:,0]>=x.min()) & (lo[:,1]<=y.max()) & (hi[:,1]>=y.min()))
                pieces=[];ids=[]
                for j in np.flatnonzero(accept):
                    f=faces[j]
                    poly=_clip_polygon(pts[f]) if code[f].any() else pts[f]
                    for k in range(1,len(poly)-1):
                        pieces.append(poly[[0,k,k+1]])
                        ids.append(offset+start+j)
                if not pieces:continue
                depths=_sparse_depths(np.asarray(pieces),x,y,size)
                picked=depths.argmin(axis=0)
                v=depths[picked,np.arange(len(rc))]
                better=v<nearest
                winners[better]=np.asarray(ids)[picked[better]]
                nearest[better]=v[better]
        offset+=len(mesh.faces)
    return winners

def timing(fn):
    start=perf_counter_ns();value=fn()
    return value,(perf_counter_ns()-start)/1e6

def main(site):
    sys.path.insert(0,str(site.resolve(strict=True)))
    from human_eye_plugin import attention_raster as arr
    assert Path(arr.__file__).resolve().is_relative_to(site.resolve())
    led=read(HERE/"BOUNDED_PATCH_PROBES.json");truth=read(HERE/"EXACT_WINDOWS.json");out={}
    for k in led:
        screen=k in ("visible_narrow_strip","visible_screen","hidden_screen")
        folder=HERE/("single_ray_controls" if screen else "calibration")/k
        key="p34" if screen else k
        data=read(folder/"INPUT.json" if screen else HERE/"holdout_inputs"/(key+".json"))
        frame=read(folder/"FRAME.json")
        pose=frame["pose"]
        p,display=prepare(data,data["clear_direction_world"])
        rc,setup=timing(lambda:choose_positions(data,truth[key],pose))
        fixed=(2*np.arange(arr._SPARSE_GRID_SIZE)+1)*pose["size_px"][0]//(2*arr._SPARSE_GRID_SIZE)
        uniform=[(int(r),int(c)) for r in fixed for c in fixed]
        elapsed={x:[] for x in ("localized","uniform")}
        counts={}
        masks={}
        for method in ("uniform","localized","localized","uniform","localized","uniform","uniform","localized"):
            pos=rc if method=="localized" else uniform
            collision,dt=timing(lambda:local_owners(p,display["participation_mask"],pose,pos))
            elapsed[method].append(dt);counts[method]=int(np.sum(collision==0));masks[method]=collision
        # Check host uniform contract before adjudicating actual PNG ownership.
        _,counts_shipped=arr.select_sparse_attention_view(p.meshes,[pose],object_mask=display["participation_mask"],
                    object_index=p.object_index,source_triangle_indices=p.source_triangle_indices,check_budget=lambda _:None)
        assert counts["uniform"]==counts_shipped[pose["name"]]
        with np.load(frame["arrays_path"],allow_pickle=False) as maps:
            for name,pos in (("uniform",uniform),("localized",rc)):
                r,c=np.asarray(pos).T
                assert np.array_equal(masks[name],maps["triangle_ids"][r,c])
        prefix=led[k]["observed_distinct_pixels"]
        assert [(r,c) for r,c,_ in prefix]==rc[:len(prefix)]
        assert (counts["localized"]>=16)==led[k]["lower_bound_achieved"]
        out[k]={"counts_of_64":counts,"first_16_confirmed_after":led[k]["checks"] if counts["localized"]>=16 else None,
            "reference_polygon_and_anchor_construction_ms":setup,"warm_kernel_ms":elapsed,
            "medians_ms":{m:median(v) for m,v in elapsed.items()},"rendered_pixels":led[k]["image_source_pixels"]}
    write(HERE/"SAME_COUNT_LOCALIZED_GRID.json",out)
    print([(k,v["counts_of_64"],v["first_16_confirmed_after"]) for k,v in out.items()])
if __name__=="__main__":main(Path(sys.argv[1]))
