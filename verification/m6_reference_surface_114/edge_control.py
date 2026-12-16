"""Offline comparison on already-approved development data and mathematical graphs only."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import math
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from transition import check, compare, edges_of, norms, report
from verify_scope import angles, close, face_data, geom, metric, read, visible
from edge_projection import trial


def disclose(parent,label,*,equal=False):
    spec = geom.doc(read(parent/"PLAN_LOCK.json")["plans"][label])
    reg = geom.doc(spec["reference"]["registration"])
    source = geom.doc(reg["input"])["sources"]
    def native(which):
        with np.load(BytesIO(geom.read(source[which]["native"])),allow_pickle=False) as z:
            return z["world"],z["triangles"]
    cur,tri = native("current")
    target,faces = native("historical")
    cams = geom.doc(reg["capture"]["current"])["cameras"]
    check(cams==geom.doc(reg["capture"]["historical"])["cameras"],"cameras")
    selected = []
    for name in ("front","oblique"):
        view = source["current"]["views"][name]
        prior = source["historical"]["views"][name]
        match, = [c for c in cams if c["world_camera"]==view["world_camera"]==prior["world_camera"]
                  and c["scale"]==view["scale"]==prior["scale"]]
        selected.append(match)
    cams = selected
    check(np.array_equal(tri,faces),"topology")
    s = read(parent/label/"workspace/STUDY.json")
    check(not s["trial_authorized"] and s["candidate"]["geometry"]=="analytical_estimate_only","scope")
    ids,affected,ring = [s["report"][k] for k in ("vertices","affected_faces","fixed_boundary")]
    pairs = edges_of(tri,affected,ring)
    peak = s["candidate"]["peak_mm"]
    t = s["candidate"]["fraction"]
    if equal:
        saved = read(parent.parent/"matched_001/MATCHED.json")
        peak = saved["peak_limit"]
        t = saved["total_limit"] / math.fsum(abs(cur[ids,2]-target[ids,2])*1000)
    else:
        close(t*math.fsum(abs(cur[ids,2]-target[ids,2])*1000),s["candidate"]["total_mm"])
    return cur,target,tri,pairs,ids,affected,ring,t,peak,cams


def graphs():
    a,b=np.meshgrid(np.arange(-12,13),np.arange(-12,13))
    x,y=a.flatten(),b.flatten()
    target=np.column_stack([x,y,.08*x-.03*y-.002*x*x-.001*y*y])*.001
    for k,(cx,cy) in enumerate(((0,0),(.3,.55),(-.42,.19))):
        support=np.maximum(0.,1.-((x-cx)/8)**2-((y-cy)/7)**2)**3
        for diagonal in (0,1):
            faces=[]
            for j in range(24):
                for i in range(24):
                    p=j*25+i
                    if diagonal:
                        faces.extend([(p,p+1,p+25),(p+25,p+1,p+26)])
                    else:
                        faces.extend([(p,p+1,p+26),(p,p+26,p+25)])
            tri=np.asarray(faces)
            for direction in (-1,1):
                cur=target.copy()
                cur[:,2]+=direction*.0018*support
                distances=abs(cur[:,2]-target[:,2])*1000
                ids=np.flatnonzero(distances>.021).tolist()
                affected=np.flatnonzero(np.any(np.isin(tri,ids),axis=1)).tolist()
                t=math.floor(64*min(1.,.6/max(distances),16/math.fsum(distances[ids])))/64
                peak=t*max(distances)
                perimeter={}
                for a,b,c in tri[affected]:
                    for p,q in ((a,b),(b,c),(c,a)):
                        if (q,p) in perimeter:
                            del perimeter[q,p]
                        else:
                            perimeter[p,q]=1
                children=dict(perimeter.keys())
                check(len(children)==len(perimeter),"open_ring")
                ring=[]
                start=min(children)
                p=start
                while p not in ring:
                    ring.append(p)
                    p=children[p]
                check(p==start and len(ring)==len(children),"split_ring")
                pairs=edges_of(tri,affected,ring)
                label=f"G{k+1}_{diagonal}_{direction:+}"
                yield label,(cur,target,tri,pairs,ids,affected,ring,t,peak,None)


def graph_proof(world,tri):
    # The grid is a single-valued PL graph. Camera rotation around y preserves y.
    # Positive horizontal derivative on every triangle proves injectivity on
    # every horizontal slice of the rectangular chart, including across edges.
    z=world[tri,2]
    xy=world[tri,:2]
    dz=z[:,1:]-z[:,0:1]
    grad=np.linalg.solve(xy[:,1:]-xy[:,0:1],dz[...,None])[...,0]
    slope=math.cos(math.pi/6)-np.abs(grad[:,0])*math.sin(math.pi/6)
    check(min(slope)>0,"nonpositive_projection")
    return dict(chart="rectangular_graph",minimum_oblique_horizontal_derivative=float(min(slope)))


def solve(label, inputs):
    cur,target,tri,pairs,ids,affected,ring,t,peak,cams=inputs
    before=compare(cur,target,tri,pairs)
    signed=before[0]
    orig=metric(target,cur,tri,affected)
    initial_normals=face_data(cur,tri)[0]
    start_angles=angles(cur,tri,pairs[:,2:4])
    uniform,new,proof=trial(cur,target,tri,pairs,ids,t,peak)
    reference_total=math.fsum(norms(uniform-cur)*1000)
    states={}
    for name,world in (("uniform",uniform),("projected",new)):
        if world is None:
            continue
        steps=norms(world-cur)*1000
        check(max(steps)<=peak+1.e-9 and
              np.array_equal(cur[ring],world[ring]) and
              set(np.flatnonzero(steps))<=set(ids) and
              np.all((world-cur)*(target-world)>=-1.e-18),"bounds")
        close(math.fsum(steps),reference_total)
        da,dj,weight,along=compare(world,target,tri,pairs)
        check(along<1.e-10,"tangent")
        gain=angles(world,tri,pairs[:,2:4])-start_angles
        normals=face_data(world,tri)[0]
        score=metric(target,world,tri,affected)
        errors=report(world,target,tri,pairs,before)
        original_delta=np.abs(before[1])
        excess=abs(dj)-(1.-t/2)*original_delta
        angle_error=abs(da)-abs(signed)
        if name=="projected":
            check(max(excess)<=1.e-8,"slope_limit")
        rejects=[]
        if max(angle_error)>1.e-8:
            rejects.append("angle_farther_from_target")
        if max(gain)>8:
            rejects.append("fold_above_limit")
        if np.min(np.sum(normals*initial_normals,axis=1))<=0:
            rejects.append("reversal")
        if score["rms_mm"]>=orig["rms_mm"]:
            rejects.append("no_improvement")
        if cams is None:
            view=graph_proof(world,tri)
        else:
            try:
                view=visible(world,tri,cams,affected)
            except (AssertionError,ValueError):
                view=None
                rejects.append("visibility_unproved")
        r=int(np.argmax(angle_error))
        states[name]=dict(reject=rejects,worst_angle_edge=pairs[r,:2].tolist(),
                worst_angle_change_deg=float(angle_error[r]),total_mm=math.fsum(steps),
                peak_mm=float(max(steps)),changed_allocation=int(sum(norms(uniform-world)>1.e-11)),
                moved=int(sum(steps>1.e-8)), max_absolute_reallocation_mm=float(max(norms(uniform-world))*1e3),
                slope_limit_excess=float(max(excess)), slope_limit_violations=int(sum(excess>1.e-8)),
                largest_added_dihedral_deg=max(0.,float(max(gain))), score=score, edge_quality=errors,
                visibility=view, world_digest=sha256(world.tobytes()).hexdigest())
    if cams is None:
        for base in (cur,target):
            graph_proof(base,tri)
    return dict(label=label,initial=orig,affected=len(affected),allowed=len(ids),ring=len(ring),
                fraction=t,peak_limit=peak,solver=proof,states=states)


if __name__=="__main__":
    home = Path(sys.argv[1]).resolve(strict=True)
    dest = Path(sys.argv[2]).resolve()
    dest.mkdir(exist_ok=False)
    batch=sys.argv[3]
    check(batch in ("graphs","seen"),"unknown_mode")
    if batch=="graphs":
        sequence=graphs()
    else:
        jobs=(("lee","release_001","profile",False),("equal","release_001","profile",True),
              ("deeper","release_001","deeper",False),("higher","release_001","higher",False),
              ("toward","joint_001","toward",False),("away","joint_001","away",False))
        sequence=((label,disclose(home/sub,k,equal=eq)) for label,sub,k,eq in jobs)
    out={}
    for key,task in sequence:
        start=time.perf_counter()
        row=solve(key,task)
        row["elapsed"]=time.perf_counter()-start
        raw=json.dumps(row,allow_nan=False,indent=2).encode("ascii")
        with (dest/(key+".json")).open("xb") as file:
            file.write(raw)
        out[key]=dict(sha256=sha256(raw).hexdigest(),status=row["solver"]["status"],
                      uniform=row["states"]["uniform"]["reject"],
                      projected=row["states"].get("projected",{}).get("reject"))
        print(key,out[key]["status"],out[key]["uniform"],out[key]["projected"],flush=True)
    check(len(out)==(12 if batch=="graphs" else 6),"incomplete_batch")
    with (dest/"INDEX.json").open("x",encoding="ascii") as stream:
        json.dump(dict(rows=out,application_calls=0,edits=0,mathematical_only=True),stream,allow_nan=False,indent=2)
