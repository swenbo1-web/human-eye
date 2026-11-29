"""Three supplemental promoted-depth controls with the target inclined relative to every aperture."""
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import argparse
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from partial_holdouts import PRIOR,prior,g
from subpatch_diagnostics import read,write
from source_patch_probe import clip

WHERE=HERE/"tilted_sources"
SPECS={"t51":("r17",F(1,16),F(0)),"t52":("r20",F(0),F(-1,16)),"t53":("r18",F(1,16),F(-1,32))}

def dot(a,b):return sum(x*y for x,y in zip(a,b))
def interpolate(values,pt):
    return values[0]+pt[0]*(values[1]-values[0])+pt[1]*(values[2]-values[0])
def signed(poly):return sum(p[0]*q[1]-p[1]*q[0] for p,q in zip(poly,poly[1:]+poly[:1]))
def feasible(data,key,axes):
    inv=prior.inverse(axes)
    rot=np.array(data["rotation"],dtype=int).tolist()
    def local(p):
        v=[F(x)-F(y) for x,y in zip(p,data["origin"])]
        q=[sum(F(rot[j][i])*v[j] for j in range(3)) for i in range(3)]
        return (*prior.uv(inv,q[:2]),q[2])
    tri=[local(p) for p in data["capture"]["meshes"][0]["vertices"][:3]]
    assert len({p[2] for p in tri})>=2
    rows=[]
    for sec in data["sections"]:
        ring=[[F(x) for x in p] for p in sec["local_ring_xyz"]]
        uv=[prior.uv(inv,p[:2]) for p in ring];z=ring[0][2]
        assert all(p[2]==z for p in ring) and all(p[2]<z for p in tri)
        rows.append((z,*[(min(t[i] for t in uv),max(t[i] for t in uv)) for i in range(2)]))
    poly=[(F(0),F(0)),(F(1),F(0)),(F(0),F(1))]
    for i in range(2):
        for a in rows:
            for b in rows:
                values=[(b[i+1][1]-p[i])*(a[0]-p[2])-(a[i+1][0]-p[i])*(b[0]-p[2]) for p in tri]
                poly=clip(poly,values[0]-values[1],values[0]-values[2],values[0])
    extent=abs(signed(poly)) if poly else F(0)
    if extent==0:return dict(source_fraction="0",point=None),None
    uv=tuple(sum(p[i] for p in poly)/len(poly) for i in range(2))
    point=[interpolate([p[k] for p in tri],uv) for k in range(3)]
    bounds=[(max((r[i+1][0]-point[i])/(r[0]-point[2]) for r in rows),
             min((r[i+1][1]-point[i])/(r[0]-point[2]) for r in rows)) for i in range(2)]
    assert all(a<b for a,b in bounds)
    u,v=prior.uv(axes,[(lo+hi)/2 for lo,hi in bounds])
    return dict(source_fraction=str(extent),point=list(map(str,point)),anchor_barycentric=list(map(str,(1-sum(uv),*uv)))),[float(dot(row,(u,v,1))) for row in rot]

def generate():
    folder=WHERE/"holdout_inputs";folder.mkdir(parents=True,exist_ok=False)
    idx={};answers={}
    for key,(case,k,l) in SPECS.items():
        data=deepcopy(read(PRIOR/"holdout_inputs"/(case+".json")))
        origin=list(map(F,data["origin"]));rot=[[F(x) for x in row] for row in data["rotation"]]
        def shear(p):
            delta=[F(x)-v for x,v in zip(p,origin)]
            x,y,z=(sum(rot[j][i]*v for j,v in enumerate(delta)) for i in range(3))
            return [float(o+dot(row,(x,y,z+k*x+l*y))) for o,row in zip(origin,rot)]
        for mesh in data["capture"]["meshes"][:2]:mesh["vertices"]=[shear(p) for p in mesh["vertices"]]
        data["id"]=key;data["shape"]="inclined_source"
        cap=data["capture"];s=sha256(g.canonical(cap["meshes"])).hexdigest()
        cap["revision"]="offline:"+s;cap["host_identity"]["document_epoch"]=s;cap["capture_state"]["instance_id"]="capt-"+s[:16]
        result,direction=feasible(data,key,prior.SPECS[case][2])
        data["clear_direction_world"]=direction
        # An orthogonal projection of an interior point has to land within the reference triangle.
        xy=[(F(-1,32),F(-1,32)),(F(1,32),F(-1,32)),(F(0),F(1,32))]
        norm=1+k*k+l*l
        dx,dy=F(1,4)*k/norm,F(1,4)*l/norm
        poly=xy[:]
        for a,b in zip(xy,xy[1:]+xy[:1]):
            ex,ey=b[0]-a[0],b[1]-a[1]
            poly=clip(poly,ey,-ex,ey*(a[0]-dx)-ex*(a[1]-dy))
        assert abs(signed(poly))>0
        gap2=F(1,16)/norm
        result.update(squared_gap_m2=str(gap2),normal_world_target_to_ref=[str(dot(row,(k,l,-1))) for row in rot],
                     source_tilt_local=[str(k),str(l)],plane_bounds_overlap_fraction=str(abs(signed(poly))/abs(signed(xy))))
        data["expected_gap_m"]=float(gap2)**.5
        raw=g.canonical(data);(folder/(key+".json")).write_bytes(raw)
        idx[key]=dict(sha256=sha256(raw).hexdigest(),open=direction is not None,shape=data["shape"],section_count=len(data["sections"]))
        answers[key]=result
    (folder/"INDEX.json").write_bytes(g.canonical(idx));write(WHERE/"TRUTH.json",answers)
    print([(k,v["source_fraction"],v["squared_gap_m2"]) for k,v in answers.items()])

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("step");cli.add_argument("arm",nargs="?");cli.add_argument("site",nargs="?",type=Path)
    opt=cli.parse_args()
    if opt.step=="generate":generate()
    elif opt.step=="run":prior.prev.harness(WHERE).run(opt.arm,opt.site)
    else:raise SystemExit("Unknown command")
