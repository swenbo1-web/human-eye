"""Evidence for measured endpoints with residual uncertainty at every location."""
from pathlib import Path
from fractions import Fraction as F
from itertools import product
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need
import uncertainty_run as study
import surface_error as se
import observed_run as obs
import uncertainty_close as uc
import verify_uncertainty as vu
import proof_io as io
import certified_band as cb
import sparse_support as sp
from trajectory import chord_vectors
from mixture import CORNERS


def actions():
    first=uc.frozen()
    additions=io.unbox(HERE/'additional.json.gz',vu.ADDITIONAL)['cases']
    for k,jobs,v in study.inputs():
        if k not in obs.NAMES:
            continue
        row=first[k]['arms']['independent'][str(obs.R)]
        row=row if row['status']=='constructed'else additions[k]
        need(row['status']=='constructed')
        yield k,jobs,io.key(jobs[0].xyz,row['key']),row


def corner_limits(m,tri,arm,bits):
    need(cb.EPS==4*m.width and m.width==obs.R)
    return {i:(m.nominal[arm][i]-m.jobs[0].sign*m.pulse*(4-3*b),
               m.nominal[arm][i]+m.jobs[0].sign*m.pulse*(4-3*b))for i,b in zip(tri,bits)}


def local(jobs,y):
    """Exact monotone local obligations for a fixed motion, not a bound for others."""
    a=jobs[0]
    model=se.Tube(jobs,obs.R,'independent')
    _,end=model.moved(y)
    edges=set()
    for z in [y,io.endpoint(a,y)]:
        for i in np.flatnonzero(z!=a.xyz[:,2]).tolist():
            h=min(F(a.sign*1000)*(F(float(j.target[i,2]))-F(float(z[i])))for j in jobs)
            need(h>=obs.R)
            if h<cb.EPS:
                edges.add((i,))
    for f,(tri,n,vertices)in model.rows.items():
        e=chord_vectors(end,tri)
        if e[0]*n[2]==n[0]*e[2] and e[1]*n[2]==n[1]*e[2]:
            continue
        for bits in CORNERS:
            subset=tuple(sorted(i for i,b in zip(tri,bits)if not b))
            for s in range(2):
                z=corner_limits(model,tri,s,bits)
                if any(not io.no_loss(n,e,chord_vectors(
                    {i:(*model.base[i][:2],z[i][r])for i,r in zip(tri,u)},tri)) for u in CORNERS):
                    need(subset)
                    edges.add(subset)
                    break
    return sp.minimal(edges)


def tables(jobs,y,cm,edges):
    """Independent pattern tables. The temporary atlas has local, not global,
    face bits. Do not feed this object to a geometric witness checker.
    """
    import copy
    m=se.Tube(jobs,obs.R,'independent')
    fixed={s[0]for s in edges if len(s)==1}
    out={f:{}for f in m.rows}
    for bits in CORNERS:
        block=copy.copy(m)
        block.rows={}
        for f,(tri,n,old)in m.rows.items():
            absent={i for i,b in zip(tri,bits)if not b}
            if absent&fixed or any(set(x)<=absent for x in edges):
                continue
            choices=[]
            for side in range(2):
                z=corner_limits(m,tri,side,bits)
                for signs in CORNERS:
                    loc=tuple(z[i][r]for i,r in zip(tri,signs))
                    raw={i:(*m.base[i][:2],a) for i,a in zip(tri,loc)}
                    choices.append((chord_vectors(raw,tri),loc))
            block.rows[f]=tri,n,choices
        for side in range(2):
            rows=se.Budget(block,side).terms(y,F(cm[side]))
            for f,t in rows.items():
                out[f].setdefault(bits,[]).append(t)
    return out


def suggest(jobs,y,ks,edges,seconds=30.0):
    """MILP feasible point under a valid area certificate. Recheck the integer
    set from scratch. Optimizer claims on the number of sites are not proofs.
    """
    import highspy as hp
    import cones
    ok=hp.HighsStatus.kOk
    data=tables(jobs,y,ks,edges)
    m=cones.make_solver()
    need(m.setOptionValue('time_limit',seconds)==ok)
    need(m.setOptionValue('mip_rel_gap',.01)==ok)
    j=jobs[0]
    n=sorted(set(j.patch.ravel().tolist()))
    costs=[]
    floors=[]
    def var(cost=0,lo=0):
        costs.append(cost)
        floors.append(lo)
        return len(costs)-1
    x={i:var(1)for i in n}
    weights={f:{s:var()for s in local}for f,local in data.items()}
    margins={(side,f):var(0,-np.inf)for side in range(2)for f in data}
    compensators={(side,f,k):var(0,-np.inf)for side in range(2) for f in data for k in range(3)}
    nvars=len(costs)
    cap=np.full(nvars,np.inf)
    cap[:len(x)]=1
    need(m.addCols(nvars,np.array(costs,'d'),np.array(floors,'d'),cap,0,[],[],[])==ok)
    need(m.changeColsIntegrality(len(x),np.arange(len(x),dtype=np.int32),np.ones(len(x),dtype=np.uint8))==ok)
    first=[0]
    high=[]
    low=[]
    ids=[]
    vals=[]
    def add(row,a,b):
        for i,w in row:
            if w:
                ids.append(i)
                vals.append(float(w))
        first.append(len(vals))
        low.append(float(a))
        high.append(float(b))
    groups={}
    for f,table in data.items():
        tri=j.tri[f].tolist()
        w=weights[f]
        add([(c,1)for c in w.values()],1,1)
        for k,i in enumerate(tri):
            add([(c,u[k])for u,c in w.items()]+[(x[i],-1)],0,0)
            groups.setdefault(i,[]).append((f,k))
        for side in range(2):
            for h,pattern in enumerate(CORNERS):
                # Costs scale is mm^4 times the archive denominator. A bit
                # belongs to the same point at every incident face.
                row=[(c,table[u][side][h]/10**11) for u,c in w.items()]
                row.extend((compensators[side,f,k],b)for k,b in enumerate(pattern) if b)
                add(row+[(margins[side,f],-1)],0,np.inf)
    for s in range(2):
        add([(margins[s,f],1)for f in data],1.e-5,np.inf)
        for group in groups.values():
            add([(compensators[s,f,k],1)for f,k in group],0,0)
    need(m.addRows(len(low),low,high,len(ids),first,ids,vals)==ok)
    rc=m.run()
    sol=m.getSolution()
    need(sol.value_valid,str((rc,m.getModelStatus())))
    core=[i for i,c in x.items() if sol.col_value[c]>.5]
    need(all(set(core)&set(e) for e in edges))
    return dict(proposed=core,info=str(m.getModelStatus()),duration=m.getRunTime(),
        numerical_objective=m.getObjectiveValue(),total=len(n),unknown_optimality=True)
