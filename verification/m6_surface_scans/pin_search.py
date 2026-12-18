"""Search proposals for the sparse evidence test. Never trust LP status as a proof."""
from pathlib import Path
import math
import numpy as np
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need
from energy_questions import BITS,Contents,DEN,GRID,strength
import certified_band as cb
import curved_budget as cv
import proof_io as io
import uncertainty_run as ur
import sparse_support as sg
import cones

ORIGINAL='4bb2cf6a8fc5194bba9fa055298957b6789dfc50202b32eb2df513acc3094d37'


def records():
    first=io.unbox(HERE/'sparse.json.gz',ORIGINAL)['cases']
    plans=sg.plans()
    for k,jobs,initial in ur.inputs():
        for letter,rec in first[k].items():
            if rec['first']['proved']:
                continue
            raw,h=plans[k][letter]
            key=initial if raw is None else io.key(jobs[0].xyz,raw)
            losses=[n for n,a in enumerate(rec['first']['energy'])if not a['proof']['verified']]
            need(len(losses)==1)
            tbl=Contents(jobs,key,losses[0],[e for e,cause in rec['cuts']])
            yield k,letter,rec,tbl


def signs(t,known=(),seeds=(),cycles=4):
    # Minimize an approximate fractional gain one bit at a time.
    forced=set(known)
    base=dict(zip(t.free,seeds))
    x={i:0 if i in forced else base.get(i,0) for i in t.all}
    current=[table[tuple(x[i]for i in tri)] for table,tri in zip(t.table,t.tris)]
    a,b,c,_,_=map(sum,zip(*current))
    for _ in range(cycles):
        count=0
        for i in t.free:
            if i in forced:
                continue
            def value(q):
                x[i]=q
                aa,bb,cc=a,b,c
                updates={}
                for f in t.incident[i]:
                    v=t.table[f][tuple(x[l] for l in t.tris[f])]
                    aa+=v[0]-current[f][0]
                    bb+=v[1]-current[f][1]
                    cc+=v[2]-current[f][2]
                    updates[f]=v
                return math.sqrt(aa/cc)-math.sqrt(bb/cc),q,aa,bb,cc,updates
            old=x[i]
            _,x[i],a,b,c,updates=min(value(q)for q in (-1,1))
            for f,v in updates.items():
                current[f]=v
            count+=int(x[i]!=old)
        if count==0:
            break
    return [x[i]if i not in forced else base[i]for i in t.free]


def optimize(t,weights,budget,force=(),exclude=(),integer=False):
    import highspy as hp
    scale=DEN//1000
    order={v:k for k,v in enumerate(t.free)}
    solver=cones.make_solver()
    ok=hp.HighsStatus.kOk
    first=len(order)
    cost=np.r_[np.zeros(first),-np.array(weights,float).ravel()/scale]
    size=len(cost)
    yes=t.fixed|set(force)
    no=set(exclude)
    low=np.zeros(size)
    high=np.full(size,np.inf)
    high[:first]=1.
    for i in force:
        low[order[i]]=1.
    for i in no:
        high[order[i]]=0.
    for f,tri in enumerate(t.tris):
        for h,bits in enumerate(BITS):
            if any((i in yes and not b)or (i in no and b)for i,b in zip(tri,bits)):
                high[first+8*f+h]=0.
    need(solver.addCols(size,cost,low,high,0,[],[],[])==ok)
    if integer:
        solver.setOptionValue("mip_abs_gap",1.e-10)
        solver.setOptionValue("mip_rel_gap",1.e-10)
        need(solver.changeColsIntegrality(first,np.arange(first,dtype=np.int32),np.ones(first,dtype=np.uint8))==ok)
    start=[0]
    col=[]
    val=[]
    left=[]
    right=[]
    def add(row,l,u):
        for i,v in row:
            col.append(i)
            val.append(v)
        start.append(len(col))
        left.append(l)
        right.append(u)
    add([(order[i],1.)for i in t.free],-np.inf,budget-len(t.fixed))
    for cut in t.cuts:
        add([(order[i],1.)for i in cut],1.,np.inf)
    links=[]
    for f,tri in enumerate(t.tris):
        base=first+8*f
        add([(base+h,1.)for h in range(8)],1.,1.)
        for pos,i in enumerate(tri):
            if i in t.fixed:
                continue
            links.append((f,pos,len(left)))
            add([(order[i],-1.)]+[(base+h,1.)for h,w in enumerate(BITS) if w[pos]],0.,0.)
    need(solver.addRows(len(left),left,right,len(col),start,col,val)==ok)
    need(solver.run()==ok and solver.getModelStatus()==hp.HighsModelStatus.kOptimal)
    sol=solver.getSolution()
    dual=sol.row_dual
    transfer=[[0,0,0]for t in t.tris]
    if not integer:
        for f,k,r in links:
            transfer[f][k]=round(dual[r]*scale)
    price=dict(links=transfer,cuts=[max(0,round(dual[i+1]*scale))for i in range(len(t.cuts))])
    proof=t.certify(weights,budget,price,force,exclude)
    objective=-solver.getObjectiveValue()*scale
    pin={i:sol.col_value[index]for i,index in order.items()}
    choose=sorted(yes|{i for i,a in pin.items()if a>.5})
    frac=[i for i,a in pin.items()if 1.e-6<a<1.-1.e-6]
    return dict(price=price,upper=proof,objective=objective,sel=choose,fractional=frac)


def roots(t,policy,depth=4):
    cells=t.family(policy)
    lower=len(t.fixed)
    lo,hi=t.sectors(cells)
    idx=(lo+hi)//2
    base=t.upper(cells,idx,idx)
    a,b=sg.optimal(t.edges)
    results={}
    left=len(a)-1
    right=len(t.all)
    while right-left>1:
        budget=(left+right)//2
        r=optimize(t,base,budget)
        results[budget]=r
        if r['upper']<=0:
            left=budget
        else:
            right=budget
    return right,idx,results[right],results.get(left)
