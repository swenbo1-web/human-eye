"""Classify every changed image edge against the projected original source face and adjacent depth."""
from collections import Counter
from pathlib import Path
import json
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def read(p):return json.loads(p.read_bytes())
def check(frame,scene,who):
    index,=[i for i,m in enumerate(scene["meshes"]) if m["name"]==who]
    mesh=scene["meshes"][index]
    tri=np.asarray(mesh["vertices"])[mesh["faces"][0]]
    view=frame["pose"];w,h=view["size_px"]
    vp=np.asarray(view["projection_matrix"])@view["view_matrix"]
    q=np.column_stack((tri,np.ones(3)))@vp.T
    xy=((q[:,:2]/q[:,3,None]+1)*[.5,-.5]+[0,1])*[w-1,h-1]
    sign=np.sign(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(xy,np.roll(xy,-1,axis=0))))
    r,c=np.ogrid[:h,:w];inside=np.ones((h,w),bool)
    for (x,y),(xx,yy) in zip(xy,np.roll(xy,-1,axis=0)):
        inside &= sign*((xx-x)*(r+.5-y)-(yy-y)*(c+.5-x))>=0
    with np.load(frame["arrays_path"],allow_pickle=False) as maps:
        rgb=maps["color"].astype(np.int16);depth=maps["depth"]
        mask=(maps["owners"]==index)&(maps["triangle_ids"]==maps["face_patch_offsets"][index])
        assert np.all(~mask|inside)
        counts=Counter();maxima=Counter()
        for axis in (0,1):
            ends=[slice(None),slice(None)];ends[axis]=slice(1,None);b=tuple(ends);ends[axis]=slice(None,-1);a=tuple(ends)
            for i,j in ((a,b),(b,a)):
                pairs=mask[i]&~mask[j]
                delta=np.abs(rgb[i]-rgb[j]).max(axis=-1)
                for tag,projection_part in (("inside_projected_source",inside[j]),("outside_projected_source",~inside[j])):
                    selected=pairs&projection_part
                    for mode,subset in (("all",selected),("rgb_different",selected&(delta>0))):
                        key=tag+"_"+mode
                        counts[key]+=int(subset.sum())
                        if subset.any():maxima[key]=max(maxima[key],int(delta[subset].max()))
                    counts[tag+"_rgb_different_and_neighbor_closer"]+=int((selected&(delta>0)&(depth[j]<depth[i]-1e-6)).sum())
        return dict(source_pixels=int(mask.sum()),unoccluded_projected_source_pixels=int(inside.sum()),counts=dict(counts),rgb_maxima=dict(maxima))
def main():
    scene=read(ROOT/"slots/B/initial_capture.json")
    r={}
    for folder in sorted((HERE/"contour_views").iterdir()):
        r[folder.name]=check(read(folder/"FRAME.json"),scene,"Piece")
    for k,who in (("h13","Piece"),("v71","Piece v71")):
        fr=read(ROOT/"slots/B/cases"/k/"PRODUCER.json")["frames"][0]
        r["live_"+k]=check(fr,scene,who)
    assert r["live_h13"]==r["RECTANGULAR_CHANNEL_0"]
    data=read(HERE/"FRAME_CONTRAST.json")
    for k,v in data["views"].items():
        d=r[k]["counts"];assert sum(d[key] for key in ("inside_projected_source_all","outside_projected_source_all"))==v["boundary"]["pixel_pairs"]
    (HERE/"CONTOUR_IDENTITY.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf8")
    print([(n,q["counts"]["inside_projected_source_rgb_different"],q["counts"]["outside_projected_source_rgb_different"],q["rgb_maxima"]) for n,q in r.items()])
if __name__=="__main__":main()
