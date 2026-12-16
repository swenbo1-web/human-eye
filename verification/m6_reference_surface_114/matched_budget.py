"""Numerical comparison on one previously published pair, with no editing authority."""
import json
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_scope import angles, close, face_data, geom, load, metric, read, trace, visible


def projection(z, upper, amount):
    """Euclidean projection onto one capped simplex."""
    geom.check(len(z) and z.shape==upper.shape and np.isfinite([z,upper]).all()
               and min(upper)>=0 and 0<=amount<=math.fsum(upper),"infeasible budget")
    lo,hi=min(z-upper),max(z)
    for _ in range(64):
        lam=(lo+hi)*.5
        values=np.clip(z-lam,0,upper)
        if math.fsum(values)>amount:
            lo=lam
        else:
            hi=lam
    close(math.fsum(values),amount,1.e-10)
    return values


def quadratic(H, b, upper, amount):
    """Minimize (x/2)'Hx - b'x subject to 0 <= x <= upper, sum x = amount."""
    values=np.linalg.eigvalsh(H)
    geom.check(values[0]>0 and np.allclose(H,H.T,atol=1.e-10,rtol=0),"not a convex objective")
    x=projection(upper*.5,upper,amount)
    for step in range(1,5001):
        y=projection(x-(H@x-b)/values[-1],upper,amount)
        if np.max(np.abs(x-y))<1.e-13:
            x=y
            break
        x=y
    # A transferable infinitesimal from positive i to unsaturated j cannot reduce the objective.
    grad=H@x-b
    i,j=np.flatnonzero(x>1.e-10),np.flatnonzero(x<upper-1.e-10)
    gap=max(0.,max(grad[i])-min(grad[j])) if len(i)*len(j) else 0.
    geom.check(gap<=1.e-9 and np.all((0<=x)&(x<=upper)),"first-order optimum")
    return x,dict(iterations=step,condition=values[-1]/values[0],max_transfer_gain=gap)


def matrix(ref, faces):
    """Consistent mass and intrinsic linear finite-element stiffness on a triangle mesh."""
    edges=set()
    active, mapping = np.unique(faces,return_inverse=True)
    codes=mapping.reshape(faces.shape)
    M=np.zeros((len(active),len(active)))
    K=np.zeros_like(M)
    D=np.array([[-1.,1.,0.],[-1.,0.,1.]])
    for t,idx in zip(faces,codes,strict=True):
        for pair in zip(t,np.roll(t,-1)):
            edges.add(tuple(sorted(pair)))
        tangents=D@ref[t]
        gram=tangents@tangents.T
        area=.5*math.sqrt(np.linalg.det(gram))
        geom.check(area>1.e-12,"flat element")
        pos=np.ix_(idx,idx)
        M[pos]+=area*(np.eye(3)+1)/12
        K[pos]+=area*(D.T@np.linalg.solve(gram,D))
    spacing=float(np.median([np.linalg.norm(ref[i]-ref[j]) for i,j in edges]))
    return active,M,K,spacing


def continuous_scores(past, trial, faces):
    """Re-evaluate each integral by separate midpoint quadrature and a 3D gradient."""
    a,b,c=(past[faces]*1000).transpose(1,0,2)
    cross=np.cross(b-a,c-a)
    twice=np.linalg.norm(cross,axis=1)
    n=cross/twice[:,None]
    diff=(past[faces,2]-trial[faces,2])*1000
    near=(diff+np.roll(diff,1,axis=1))*.5
    tangent=np.zeros_like(n)
    for p,q,d in zip((b,c,a),(c,a,b),diff.T):
        tangent+=d[:,None]*np.cross(n,q-p)/twice[:,None]
    return float(twice@(near**2).mean(1)*.5),float(twice@(tangent**2).sum(1)*.5)


def matched(base,past,tri,affected,ids,budget,peak):
    verts,M,K,spacing=matrix(past*1000,tri[affected])
    positions=np.searchsorted(verts,ids)
    geom.check(np.array_equal(verts[positions],ids),"wrong support")
    depth=(past[verts,2]-base[verts,2])*1000
    sign=float(np.sign(depth[positions][0]))
    geom.check(sign and min(depth[positions]*sign)>0,"inconsistent direction")
    upper=np.minimum(depth[positions]*sign,peak)
    uniform=depth[positions]*sign*(budget/sum(abs(depth[positions])))
    geom.check(np.all(uniform<=upper),"uniform solution out of bounds")
    values={}
    for label,weight in (("continuous",None),("area_only",0.),("area_and_gradient",spacing**2/16)):
        if weight is None:
            x,cert=uniform,None
        else:
            objective=M+weight*K
            H=objective[np.ix_(positions,positions)]
            b=sign*objective[positions]@depth
            x,cert=quadratic(H,b,upper,budget)
        delta=depth.copy()
        delta[positions]-=sign*x
        world=base.copy()
        world[ids,2]+=sign*x/1000
        mse,grad=continuous_scores(past,world,tri[affected])
        close(mse,delta@M@delta)
        close(grad,delta@K@delta)
        close(sum(x),budget)
        values[label]=world,dict(weight_mm2=weight,certificate=cert,integrated_squared_depth=mse,
                                 integrated_squared_gradient=grad,spacing_mm=spacing)
    return values


def compare(parent,pair,score,cold):
    cfg=geom.doc(read(parent/"PLAN_LOCK.json")["plans"]["profile"])
    scope=cfg["reference"]["scope"]
    src=json.loads(load(pair,scope["pair_sha256"]))["cases"]["registered"]["sources"]
    with np.load(geom_path(src["current"]["native"]),allow_pickle=False) as data:
        base,tri=data["world"],data["triangles"]
    with np.load(geom_path(src["historical"]["native"]),allow_pickle=False) as data:
        geom.check(np.array_equal(data["triangles"],tri), "different history")
        past=data["world"]
    study=read(parent/"profile/workspace/STUDY.json")
    params=read(parent/"profile/workspace/m4_actual/LIVE.json")["binding"]
    cams=[c for c in params["cameras"] if c["world_camera"] in
          [src["current"]["views"][key]["world_camera"] for key in ("front","oblique")]]
    ids,affected,edges=trace(tri,base,past,scope,study)
    s=json.loads(load(score,"f535f801a7dcf703056354072db3d71b61849d5e6d4dc0028882f0dca77c1c33"))
    budget,peak=s["travel_mm"],s["peak_mm"]
    with np.load(geom_path(dict(path=str(cold),bytes=cold.stat().st_size,
                     sha256="e2308e8b9fc44a9e549e6fea77a58e64d4739b0ec961ffe138e23695a4d524e4")),
                     allow_pickle=False) as data:
        saved=data["xyz"]
        geom.check(np.array_equal(data["faces"],tri) and np.array_equal(data["off"],base),"wrong baseline")
    fixed=s["domains"]["fixed_067"]["ids"]
    measured={row["triangle"] for row in study["report"]["stations"]}|{6819}
    domains=dict(affected=affected,fixed=fixed,without_probe_faces=sorted(set(fixed)-measured))
    angle0=angles(base,tri,edges)
    n0=face_data(base,tri)[0]
    proposals=matched(base,past,tri,affected,ids,budget,peak)
    rows={}
    for name,(world,opt) in dict(saved112=(saved,None),**proposals).items():
        change=1000*(world-base)
        actual=np.linalg.norm(change,axis=1)
        close(math.fsum(actual),budget)
        geom.check(max(actual)<=peak+1.e-10 and not np.any(change[:,:2]) and
                   set(np.flatnonzero(actual))<=set(ids),"overspend")
        geom.check(not np.any((world-past)*(base-past)<-1e-18) and
                   not np.any((world-base)*(past-base)<-1e-18),"wrong direction")
        n=face_data(world,tri)[0]
        gain=angles(world,tri,edges)-angle0
        turning=max(gain)
        proof=visible(world,tri,cams,affected)
        safe=bool(np.all((n[affected]*n0[affected]).sum(1)>0) and turning<=8.)
        scores={k:metric(past,world,tri,v) for k,v in domains.items()}
        joint=safe
        if opt is not None:
            for k in ("fixed","without_probe_faces"):
                target=rows["saved112"]["scores"][k]
                for f in ("rms_mm","face_angle_rms_deg"):
                    joint &= bool(scores[k][f]<target[f])
                joint &= bool(scores[k]["beyond_105um_mm2"]<=target["beyond_105um_mm2"]+1.e-10)
        rows[name]=dict(optimisation=opt,moved=int(np.count_nonzero(actual)),peak_mm=max(actual),
                        total_mm=sum(actual),bend_deg=turning,bend_pair=edges[np.argmax(gain)].tolist(),
                        proof=proof,scores=scores,safe_geometry_checks=safe,
                        all_measures_improved=joint if opt is not None else None,
                        displacement_mm=actual[ids].tolist())
    return dict(vertices=ids,peak_limit=peak,total_limit=budget,conditions=rows,writes=0,
                historical_label="seen pair",trial_authorized=False)


def geom_path(item):
    from io import BytesIO
    return BytesIO(geom.read(item))


if __name__=="__main__":
    results=compare(*[Path(i) for i in sys.argv[1:5]])
    with Path(sys.argv[5]).open("x", encoding="ascii") as out:
        json.dump(results,out,allow_nan=False,indent=2)
    print(json.dumps({k:[v["peak_mm"],v["bend_deg"],v["scores"]["fixed"]["rms_mm"],
                         v["scores"]["fixed"]["beyond_105um_mm2"],v["scores"]["fixed"]["face_angle_rms_deg"],
                         v["all_measures_improved"]] for k,v in results["conditions"].items()}))
