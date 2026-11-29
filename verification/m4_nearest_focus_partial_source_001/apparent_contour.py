"""Test whether a visible color edge can be attributed to the source silhouette at the adjacent pixel."""
from collections import Counter
from pathlib import Path
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from subpatch_diagnostics import read,write

def count(frame,cap,name):
    owner,=[i for i,m in enumerate(cap["meshes"]) if m["name"]==name]
    mesh=cap["meshes"][owner]
    tri=np.asarray(mesh["vertices"])[mesh["faces"][0]]
    pose=frame["pose"];w,h=pose["size_px"]
    assert np.array_equal(pose["projection_matrix"][-1],[0,0,0,1])
    view=np.c_[tri,np.ones(3)]@np.asarray(pose["view_matrix"]).T
    q=view@np.asarray(pose["projection_matrix"]).T
    xy=((q[:,:2]/q[:,3,None]+1)*[.5,-.5]+[0,1])*[w-1,h-1]
    plane=np.linalg.solve(np.c_[xy,np.ones(3)],-view[:,2])
    rows,cols=np.ogrid[:h,:w];r=rows+.5;c=cols+.5
    depth_at_center=plane[0]*c+plane[1]*r+plane[2]
    winding=np.sign(sum(p[0]*q[1]-p[1]*q[0] for p,q in zip(xy,np.roll(xy,-1,axis=0))))
    inside=np.ones((h,w),bool)
    for (x,y),(xx,yy) in zip(xy,np.roll(xy,-1,axis=0)):
        inside &= winding*((xx-x)*(r-y)-(yy-y)*(c-x))>=0
    counts=Counter();names=Counter();margin=[];ambiguous=[]
    with np.load(frame["arrays_path"],allow_pickle=False) as maps:
        rgb=maps["color"].astype(np.int16);z=maps["depth"];owners=maps["owners"]
        target=(owners==owner)&(maps["triangle_ids"]==maps["face_patch_offsets"][owner])
        assert np.all(inside[target])
        residual=np.abs(z[target]-depth_at_center[target])
        assert residual.size>0 and residual.max()<1e-10
        for axis in (0,1):
            sel=[slice(None),slice(None)];sel[axis]=slice(None,-1);left=tuple(sel);sel[axis]=slice(1,None);right=tuple(sel)
            for ia,ib in ((left,right),(right,left)):
                boundary=target[ia]&~target[ib]
                contrast=np.abs(rgb[ia]-rgb[ib]).max(axis=-1)
                delta=depth_at_center[ib]-z[ib]
                for raw in np.argwhere(boundary):
                    ix=tuple(raw)
                    region="inside" if inside[ib][ix] else "outside"
                    d=delta[ix]
                    side="front" if d>1e-7 else ("back" if d < -1e-7 else "coplanar_or_near")
                    tag=region+"_"+side
                    counts[tag+"_all"]+=1
                    if contrast[ix]>0:
                        counts[tag+"_rgb_changed"]+=1
                        who=int(owners[ib][ix]);names[cap["meshes"][who]["name"] if who>=0 else "background"]+=1
                        if np.isfinite(d):margin.append(float(abs(d)))
                        if side=="coplanar_or_near":ambiguous.append(list(map(int,ix)))
        return {"source_pixels":int(target.sum()),"boundary_pairs":sum(v for k,v in counts.items() if k.endswith("_all")),
                "adjacent_depth_vs_extrapolated_source_plane":dict(counts),"rgb_change_neighbors":dict(names),
                "visible_colored_edge_with_outside_neighbor_behind_source":counts["outside_back_rgb_changed"],
                "smallest_abs_depth_separation_m_at_rgb_change":min(margin) if margin else None,
                "max_source_depth_reconstruction_error_m":float(residual.max()),"near_ties_at_rgb_changes":ambiguous}

if __name__=="__main__":
    scene=read(ROOT/"slots/B/initial_capture.json");out={}
    truth=read(ROOT/"preflight/fixture/TRUTH.json")["cases"]
    for case in ("r17","r20"):
        frame=read(ROOT/"slots/B/cases"/case/"PRODUCER.json")["frames"][0]
        out[case]=count(frame,scene,truth[case]["target"])
    write(HERE/"APPARENT_CONTOUR.json",out)
    print(out)
