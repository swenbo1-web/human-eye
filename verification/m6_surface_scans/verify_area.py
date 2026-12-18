"""Evidence required at nonzero residual width. Optimizer-free re-evaluation.

Construct an adverse field per binary set using a distinct integer scale
and area formula. Independently enumerate each forbidden combination on
each face. Numerics from a MIP do not enter a minimum-cardinality claim.
"""
from pathlib import Path
from itertools import combinations,product
from fractions import Fraction as F
import sys,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
from trajectory import dot
import proof_io as io
import area_run as first
import area_close as ac
import observed_run as source
import observed_price as op
import finite_reading as fr
import certified_band as cb
import surface_error as se
import finite_cells as fc
import curved_budget as cv
import verify_uncertainty as vu
import verify_sparse as vs
import verify_band as vb
import verify_reading as vr
import sparse_support as sp
import reading_close as rc

END='654fe81ecaa8a72fbf4e8968260a52777fd9b66e723f1844dc5f6fd6a8c7dd34'


def obligations(jobs,key):
    excluded=set()
    j=jobs[0]
    lo=j.xyz[:,2]
    end=io.endpoint(j,key)
    old=io.fixed_rows(j,lo)
    new=io.fixed_rows(j,end)
    for v in (key,end):
        for i in np.flatnonzero(v!=lo).tolist():
            gap=min(F(j.sign*1000)*(F(float(t.target[i,2]))-F(float(v[i])))for t in jobs)
            need(gap>=source.R)
            if gap<cb.EPS:
                excluded.add((i,))
    for t in jobs:
        d,initial,target,z=vs.unit_domain(t,key)
        need(d%500==0)
        for ids in t.patch.tolist():
            b=io.chart_normal(old,ids)
            a=io.chart_normal(new,ids)
            if a[0]*b[2]==a[2]*b[0]and a[1]*b[2]==a[2]*b[1]:
                continue
            for code in product((-4,-1,1,4),repeat=3):
                touched=tuple(sorted(i for i,s in zip(ids,code)if abs(s)==4))
                if touched in excluded:
                    continue
                values={i:(*initial[i][:2],target[i]+s*(d//500))for i,s in zip(ids,code)}
                if vs.tilt_lost(b,a,io.chart_normal(values,ids)):
                    excluded.add(touched)
    return sp.minimal(excluded)


def columns(job,y,signs):
    d,old,goal,after=vs.unit_domain(job,y)
    need(len(signs)==len(old) and all(type(s)is int and abs(s)==1 for s in signs) and d%500==0)
    columns={i:(d//500)*job.sign*s for i,s in zip(sorted(old),signs)}
    size=10**24
    grid=[]
    den=12*d*d
    for tri in job.patch.tolist():
        vals=[]
        for bits in vs.BITS:
            p={i:(*old[i][:2],goal[i]+(1 if b else 4)*columns[i])for i,b in zip(tri,bits)}
            n=io.chart_normal(p,tri)
            area=math.isqrt(dot(n,n)*size**2)//(2*d*d)
            olddiff=[p[i][2]-old[i][2]for i in tri]
            newdiff=[p[i][2]-after[i]for i in tri]
            squares=lambda u:sum((a+b)**2 for a,b in combinations(u,2))
            v=squares(newdiff)
            vals.append(((squares(olddiff)*(area+1)+den-1)//den,
                         v*area//den,area,(v*(area+1)+den-1)//den,area+1))
        grid.append(vals)
    return size,grid


def ceiling(j,y,edges,entry):
    forced={t[0] for t in edges if len(t)==1}
    rest=[t for t in edges if len(t)>1]
    budget=entry['count']-1
    need(budget>=len(forced))
    size,g=columns(j,y,entry['adversary'])
    pieces=entry['excluded']
    need(pieces and all(a['hi']==b['lo']for a,b in zip(pieces,pieces[1:])))
    bound=lambda i,h:sum(h(b[i]for b in cells)for cells in g)
    need(pieces[0]['lo']**2*bound(4,max)<=vs.STEP**2*bound(1,min))
    need(pieces[-1]['hi']**2*bound(2,min)>=vs.STEP**2*bound(3,max))
    margins=[]
    for part in pieces:
        l,r=F(part['lo'],vs.STEP),F(part['hi'],vs.STEP)
        need(0<l<r)
        tau=F(21,1000)
        a,b=1+2*tau/(l+r),tau*tau+2*tau*l*r/(l+r)
        den=math.lcm(a.denominator,b.denominator)
        price={i:0 for i in np.unique(j.patch).tolist()}
        total=0
        mark=part['price']
        for q,ids in zip(mark['cuts'],rest,strict=True):
            need(type(q)is int and q>=0)
            total-=q
            for i in ids:
                price[i]+=q
        cells=0
        for tri,block,z in zip(j.patch.tolist(),g,mark['links'],strict=True):
            need(len(z)==3 and all(type(u)is int for u in z))
            local=[]
            for bits,(U,V,A,_,_)in zip(vs.BITS,block):
                if all(i not in forced or bit for i,bit in zip(tri,bits)):
                    local.append(vs.DEN*(den*U-int(a*den)*V-int(b*den)*A)+dot(z,bits)*size*den)
            cells+=max(local)
            for i,u in zip(tri,z):
                price[i]-=u
        total+=sum(price[i]for i in forced)
        best=sorted([x for i,x in price.items() if x>0 and i not in forced],reverse=True)
        upper=total+sum(best[:budget-len(forced)])+F(cells,den*size)
        need(upper<=0 and part['upper']<=0)
        margins.append(float(upper/vs.DEN))
    return margins


def positive(jobs,key,entry):
    ids=entry['locations']
    need(len(ids)==entry['count'] and ids==sorted(set(ids)))
    m=fr.reading(jobs,ids,source.R)
    guard=m.check(key)
    need(guard==entry['guard'] and guard['monotone']and guard['feasible_normals'])
    side=entry['side']
    pointwise=fc.corners(jobs,ids)
    for f,(tri,n,table)in m.rows.items():
        branch=pointwise.rows[f]
        need(branch[0]==tri)
        for (_,a),(_,b)in zip(table,branch[2],strict=True):
            need(all(u*pointwise.unit==v*m.unit for u,v in zip(a,b)))
    proof=fc.verify(cv.Curved(pointwise,side),cb.Band(jobs,[]),key,entry['positive']['support'])
    need(proof['verified'] and proof==entry['positive']['proof'])
    other=se.Budget(m,1-side).verify_energy(key,entry['other']['support'])
    need(other['verified']and other==entry['other']['proof'])


def exact(jobs,key,r,extra=None):
    edges=obligations(jobs,key)
    need(list(map(list,edges))==r['cuts'])
    local,h=sp.optimal(edges)
    need(r['local']==local and h==r['calls']and r['visibility']['ok'])
    check=vu.evidence(fr.reading(jobs,local,source.R),key,r['read'])
    result=dict(local=len(local),forced=sum(len(t)==1 for t in edges))
    if check:
        need(extra is None and 'extended'not in r)
        chosen=local
    else:
        other=r['extended']['proposed']
        need(vu.evidence(fr.reading(jobs,other,source.R),key,r['verified']))
        result['first']=len(other)
        positive(jobs,key,extra)
        result['negative']=ceiling(jobs[extra['side']],key,edges,extra)
        chosen=extra['locations']
    need(not vr.fails(jobs,key,chosen,source.R))
    for job in jobs:
        need(vu.validate(job,key)['gain_mm']>.021)
    j=jobs[0]
    fixed=set(np.flatnonzero(io.endpoint(j,key)==j.xyz[:,2]).tolist())
    return dict(**result,minimum=len(chosen),locations=chosen,unmoved=len(fixed&set(chosen)),
                outside_active=len(set(chosen)-set(j.tri[j.actual_faces].ravel().tolist())))


def read_probe(jobs,record):
    code=record['status']
    ids=record['pins']
    m=fr.reading(jobs,ids,source.R)
    if code=='constructed':
        _,score=vb.result_key(m,record,False)
        return dict(verified=True,score=score,count=len(ids))
    if code=='unknown':
        record=record['supplement']
        m,info=rc.context(jobs,ids,source.R,record['side'],record['field'])
        need(info==record['info'])
    else:
        need(code=='excluded')
    return dict(verified=False,count=len(ids),upper_mm=vb.disprove(m,record))


def verify():
    early=first.original()
    docs=io.unbox(HERE/'area.json.gz',ac.AREA)['cases']
    additions=io.unbox(HERE/'area_close.json.gz',END)['cases']
    items={}
    old=source.base_choices()
    for k,jobs,u,v in first.all_answers():
        z=early[k]
        c=op.Costs(jobs,source.R)
        plan=z['plan']
        lower=c.verify(plan['prices'])
        need(lower==plan['proof']and old[k]==z['old'])
        selections=source.options(jobs,z['old'],plan)
        tests={}
        for n,d in z['tests'].items():
            need(d['pins']==selections[n])
            tests[n]=read_probe(jobs,d)
        need(len(z['old'])==tests['matched']['count'])
        r=docs[k]
        full=exact(jobs,u,r['full'])
        other=exact(jobs,v,r['new'],additions.get(k))
        j=jobs[0]
        need(0<lower['minimum']<=min(full['minimum'],other['minimum']))
        out=items[k]=dict(tests=tests,lower=lower['minimum'],full=full,altered=other,
                  all=len(np.unique(j.patch)),active=len(c.ids))
        print(k,lower['minimum'],len(z['old']),full['minimum'],other['minimum'],other['unmoved'],flush=True)
    need(set(items)==set(source.NAMES)==set(early)==set(docs))
    need(set(additions)=={k for k,r in items.items()if 'negative'in r['altered']})
    counts={n:sum(t['tests'][n]['verified']for t in items.values())for n in ['matched','own']}
    return dict(cases=items,counts=counts)


if __name__=='__main__':
    ensure_isolated()
    data=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]).resolve(),data))
    print(data['counts'])
