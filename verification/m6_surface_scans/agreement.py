"""One axial key under two specified, separately scoped target hypotheses.

Only a lower bound generated from the stored coordinates and a regenerated
upper certificate have semantic force. The LP itself proves nothing.
"""
from pathlib import Path
import sys
import math
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,hashed
from stroke import encode,evaluate,admissible
import agreement_bound as bound
import cones
import face_progress as fp
import trajectory

SIDES=64
TAU=.021


def zero(job):
    return job.xyz[:,2].astype('<f4')


def scoring(job,ids,probe):
    """Tangent to a concave reduction of the RMS in the target area."""
    H,g=job.quadratic()
    d=job.index[ids]
    H=H[np.ix_(d,d)]
    g=g[d]
    r=math.sqrt(max(1.e-30,job.initial**2+g@probe+.5*probe@(H@probe)))
    gradient=-.5*(H@probe+g)/r
    return gradient,job.initial-r-gradient@probe


def inner(jobs,ids,margins):
    blocks=[]
    for j,m in zip(jobs,margins):
        r=fp.problem(j,zero(j),ids,SIDES,m)
        if r is None:
            return None
        blocks.append(r)
    a=np.vstack([r[0] for r in blocks])
    b=np.concatenate([r[1] for r in blocks])
    top=np.minimum.reduce([r[2] for r in blocks])
    return a,b,top


def outer(jobs,ids,probe):
    """Network of necessary supporting planes. The prices are verified separately."""
    rows=[]
    for side,j in enumerate(jobs):
        u,J,t,tri=fp.slopes(j,ids,zero(j))
        faces=j.support[np.isin(j.patch,ids).any(axis=1)]
        need(np.array_equal(j.tri[faces],tri))
        pu=np.sum(u*t,axis=1)
        a=u-t*pu[:,None]
        h=np.linalg.norm(a,axis=1)
        need(np.min(pu)>0)
        p=a/np.maximum(h,1.e-18)[:,None]
        flat=h<1.e-11
        if flat.any():
            v=np.cross(np.eye(3)[np.argmin(abs(t[flat]),axis=1)],t[flat])
            p[flat]=v/np.linalg.norm(v,axis=1)[:,None]
        q=np.cross(t,p)
        seq=np.arange(SIDES)*2*math.pi/SIDES
        dirs=np.cos(seq)[None,:,None]*p[:,None,:]+np.sin(seq)[None,:,None]*q[:,None,:]
        y=u+J@probe
        w=y-t*np.sum(t*y,axis=1)[:,None]
        w/=np.maximum(1.e-18,np.linalg.norm(w,axis=1))[:,None]
        dirs=np.concatenate((dirs,w[:,None,:]),axis=1)
        norm=dirs-(h/pu)[:,None,None]*t[:,None,:]
        plane=(norm@J).reshape(-1,len(ids))
        rhs=np.maximum(0.,-np.einsum("ijk,ik->ij",norm,u).ravel())
        scales=np.max(abs(plane),axis=1)
        keep=np.flatnonzero(scales>1.e-12)
        a=plane[keep]/scales[keep,None]
        b=rhs[keep]/scales[keep]
        rows.append(dict(side=side,faces=faces,directions=dirs,keep=keep,scale=scales,
                        a=a,b=b))
    top=np.minimum.reduce([j.demand[ids] for j in jobs])
    return (np.vstack([r['a']for r in rows]),np.concatenate([r['b']for r in rows]),top),rows


def optimize(jobs,ids,base,probes):
    """Maximise the lowest of response-plane intercepts above a common motion."""
    a,b,top=base
    need(len(ids)>0 and min(top)>0.)
    objectives=[]
    for p in probes:
        for j in jobs:
            g,r=scoring(j,ids,p)
            objectives.append((-g,r))
    m,k=a.shape
    end=np.r_[np.zeros(k),-1.]
    mat=np.zeros((m+len(objectives),k+1))
    mat[:m,:k]=a
    mat[m:,:k]=np.vstack([row[0] for row in objectives])
    mat[m:,k]=1.
    rhs=np.r_[b,np.array([row[1] for row in objectives])]
    answer,dual=cones.optimize(mat,rhs,np.r_[np.zeros(k),-1.],np.r_[top,1.],end)
    return answer[:-1],answer[-1],dual[:m],dual[m:]


def compress(p,ids):
    return {str(i):float(x) for i,x in zip(ids,p) if x}


def charge(jobs,ids,v):
    if not len(ids):
        return {'face':[],'objective':[]}
    basis,rows=outer(jobs,ids,v)
    probes=[v,np.zeros(len(ids))]
    try:
        for i in range(6):
            x,target,m,c=optimize(jobs,ids,basis,probes)
            truth=min(sum((g@x,b))for j in jobs for g,b in [scoring(j,ids,x)])
            if truth>=target-1.e-6 or i==5:
                break
            probes.append(x)
        need(c.sum()>.5)
        obs=[dict(side=int(i%2),probe=compress(probes[i//2],ids),weight=float(x))
             for i,x in enumerate(c) if x>1.e-10]
        contrib=[]
        pos=0
        for r in rows:
            q=r['keep']
            for row in np.flatnonzero(m[pos:pos+len(q)]>1.e-9):
                index=q[row]
                f,w=divmod(index,SIDES+1)
                contrib.append(dict(side=r['side'],face=int(r['faces'][f]),
                       weight=float(m[pos+row]/r['scale'][index]),w=r['directions'][f,w].tolist()))
            pos+=len(q)
        need(pos==len(m))
        return dict(face=contrib,objective=obs)
    except (ArithmeticError,ValueError) as e:
        return dict(face=[],objective=[dict(side=i,probe=compress(v,ids),weight=.5)
                       for i in (0,1)],fallback=str(e))


def from_vector(j,ids,x):
    y=np.zeros(len(j.free))
    y[j.index[ids]]=x
    return encode(j,y)


def state(jobs,key):
    status=[]
    for j in jobs:
        start=zero(j)
        s=j.statistics(key)
        result=fp.progress(j,start,key)
        exact=bool(admissible(s) and result["worse"]==0)
        check=trajectory.proof(j,key) if exact else None
        status.append(dict(safe=bool(check and check['ok']),worse=result['worse'],
             wrong=result['worse_faces'],closer=result['closer'],stats=s,interval=check))
    return dict(verified=all(t['safe'] for t in status),sides=status,
                key_sha=hashed(key.astype("<f4").tobytes()),
                minimum_gain_mm=min(t['stats']['improved_mm'] for t in status))


def pose(jobs,ids,margins):
    base=inner(jobs,ids,margins)
    need(base is not None,"no_inner_hull")
    offered=np.zeros(len(ids))
    probes=[offered]
    best=0.
    for i in range(10):
        x,target,_,_=optimize(jobs,ids,base,probes)
        truth=min(g@x+b for j in jobs for g,b in [scoring(j,ids,x)])
        if i==0 or truth>best:
            best=truth
            offered=x
        if truth>=target-1.e-7:
            break
        probes.append(x)
    return from_vector(jobs[0],ids,offered),dict(iterations=i+1,predicted_mm=float(best))


def propose(jobs):
    guard=bound.propagation(jobs)
    ids=np.array(guard['remaining'],dtype=int)
    fixed=set()
    margins=[{},{}]
    tries=[]
    for _ in range(8):
        allow=np.array(sorted(set(ids.tolist())-fixed),dtype=int)
        if not len(allow):
            break
        note=dict(fixed=sorted(map(int,fixed)),unsettled=[dict(m) for m in margins])
        tries.append(note)
        try:
            key,s=pose(jobs,allow,margins)
        except (ArithmeticError,ValueError) as e:
            note["reason"]=str(e)
            if not any(margins):
                break
            for m,j in zip(margins,jobs):
                for f in m:
                    fixed.update(j.tri[f].tolist())
                m.clear()
            continue
        report=state(jobs,key)
        note.update(s,measured_mm=report['minimum_gain_mm'],
            worse=[r['wrong']for r in report["sides"]],valid=report["verified"])
        if report["verified"]:
            return key,guard,tries
        if not any(note["worse"]):
            break
        for j,m,r in zip(jobs,margins,report["sides"]):
            for f in r['wrong']:
                if f in m:
                    fixed.update(j.tri[f].tolist())
                    m.pop(f)
                else:
                    m[f]=2.e-7
    return zero(jobs[0]),guard,tries


def controls(jobs,independent):
    m=jobs[0]
    trials={}
    value=[j.motion(k) for j,k in zip(jobs,independent)]
    common=np.minimum(jobs[0].demand,jobs[1].demand)
    for name,amount in (("minimum",np.minimum(*value)),("mean",(value[0]+value[1])*.5)):
        # Do not trim an average to obey a second target or freeze an out-of-bounds position.
        y=(m.xyz[:,2]+m.sign*amount*.001).astype('<f4')
        r=state(jobs,y)
        trials[name]=dict(r,unquantized_overshoot_count=int(np.count_nonzero(amount>common)))
    ids=np.array(bound.models(jobs),dtype=int)
    trials['scalar']=dict(measured_mm=0.,level=0,history=[])
    if len(ids):
        for k in range(64,0,-1):
            y=from_vector(m,ids,common[ids]*(k/64.))
            if any(fp.progress(j,zero(j),y)['worse'] for j in jobs):
                trials['scalar']['history'].append(dict(k=k,status="normal"))
                continue
            row=state(jobs,y)
            if row["verified"]:
                trials['scalar'].update(measured_mm=row['minimum_gain_mm'],level=k,audit=row)
                break
            trials['scalar']['history'].append(dict(k=k,status="outside"))
    return trials


def evaluate_pair(jobs,keys,include_controls=True):
    started=time.perf_counter()
    y,guard,attempts=propose(jobs)
    report=state(jobs,y)
    need(report['verified'])
    t=time.perf_counter()
    ids=np.array(guard["remaining"],dtype=int)
    charge_list=charge(jobs,ids,jobs[0].motion(y)[ids])
    high=bound.upper(jobs,charge_list)
    low=[bound.gain(j,y)for j in jobs]
    value=min(r['verified_mm'] for r in low)
    need(value<=high["upper_mm"] and abs(value-report['minimum_gain_mm'])<1.e-9)
    status=("common" if value>TAU else ("excluded" if high['upper_mm']<=TAU else "unknown"))
    uniform=bound.continuum(jobs,y) if status=="common" else None
    result=dict(guard=guard,attempts=attempts,state=report,charges=charge_list,
                upper=high,per_target=low,verified_mm=value,classification=status,
                mixture=uniform,propose_s=t-started,certify_s=time.perf_counter()-t)
    if include_controls:
        then=time.perf_counter()
        result.update(controls=controls(jobs,keys))
        result.update(controls_s=time.perf_counter()-then)
    return y,result
