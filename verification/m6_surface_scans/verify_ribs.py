"""Recover a row basis directly from boundary intersections on the full charts."""
from fractions import Fraction as F
from pathlib import Path
from statistics import median
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated
import proof_io as io
import certified_band as cb
import verify_band as vb
import ribs
import uncertainty_run as study


def cut_edges(plane,tri,lines):
    hits=set()
    equations=[]
    counts=[]
    for axis,offset in lines:
        # Values in the two axes are signed integer numerators cleared by
        # one power of two for the chart and one rational line denominator.
        x={i:F(float(t))*1000-offset for i,t in enumerate(plane[:,axis])}
        cut=set()
        edges=set()
        for face,(i,j,k)in enumerate(tri.tolist()):
            if min(x[i],x[j],x[k])<=0<=max(x[i],x[j],x[k]):
                cut.add(face)
                edges.update((min(a,b),max(a,b))for a,b in [(i,j),(j,k),(k,i)])
        for i,j in sorted(edges):
            a,b=x[i],x[j]
            if a*b<0:
                equations.append({i:b,j:-a})
            else:
                if not a:
                    equations.append({i:F(1)})
                if not b:
                    equations.append({j:F(1)})
        counts.append(len(cut))
        hits.update(cut)
    return equations,counts,len(hits)


def pivot(eqs):
    """First reduce intersections with respect to earlier pivot rows.
    Then remove later variables. Only free variables remain on the right.
    """
    variables=set()
    rows={}
    for row in eqs:
        variables.update(row)
        v=row.copy()
        while v:
            l=min(v)
            if l not in rows:
                rows[l]={i:x/v[l]for i,x in v.items()if i!=l}
                break
            base=v.pop(l)
            for i,t in rows[l].items():
                v[i]=v.get(i,0)-base*t
                if v[i]==0:
                    del v[i]
    for l in sorted(rows,reverse=True):
        v=rows[l]
        for i in list(v):
            if i in rows:
                t=v.pop(i)
                for j,c in rows[i].items():
                    v[j]=v.get(j,0)-c*t
                    if not v[j]:
                        del v[j]
        need(not set(v).intersection(rows))
    return variables,rows


def lengths(j,lines):
    # Projected trace length summed across intersected triangles. A shared
    # collinear edge or a second layer is intentionally counted per triangle.
    total=0.
    for axis,off in lines:
        p=j.mm[j.tri,:2]
        v=p[:,:,axis]-float(off)
        for f in np.flatnonzero((v.min(axis=1)<=0)&(v.max(axis=1)>=0)):
            meas=[]
            for i in range(3):
                a,b=v[f,i],v[f,i-1]
                l,r=p[f,i,1-axis],p[f,i-1,1-axis]
                if a*b<0:
                    meas.append((a*r-b*l)/(a-b))
                if a==0:
                    meas.append(l)
            if meas:
                total+=max(meas)-min(meas)
    return float(total)


def interval(j,lines):
    eqs,counts,nfaces=cut_edges(j.xyz,j.tri,lines)
    verts,basis=pivot(eqs)
    ids=set(j.patch.ravel().tolist())&verts
    exact={i for i in ids if i in basis and not basis[i]}
    need(ids==exact,"residual ambiguity on the scoring region")
    expected=dict(rank=len(basis),vertices=len(verts),relevant=len(ids),restricted_rank=len(ids),
                  latent=0,exact=len(exact),touched=counts,union=nfaces)
    return exact,expected,len(eqs),lengths(j,lines)


def receipt(jobs,key,jdata,p,measure):
    ids,expected,count,mm=measure
    need(expected==jdata['rank'])
    m=cb.Band(jobs,ids)
    state=jdata['status']
    old=m.check(key)
    summary=dict(state=state,touched=len(ids),rank=expected['rank'],intersections=count,total_mm=mm,
                 old_angle_and_magnitude=old['feasible_normals'] and old['monotone'])
    if state=='excluded':
        summary['upper']=vb.disprove(m,jdata)
    elif state=='constructed':
        move,metrics=vb.result_key(m,jdata,False)
        summary['actual']=metrics
    else:
        need(state=='unknown')
    return summary

import band_finish

BULK='04e4368b264b51b289b1d3cea7cd1e54f3605a235c0385c6110385b88ec75aed'
CLOSE='2c921cb5aaf0b0f4f9644201fb66de7cf551797f39e6dde4f8aebe9ac5fc539d'


def score():
    data=io.unbox(HERE/'ribs.json.gz',BULK)['cases']
    close=io.unbox(HERE/'ribs_close.json.gz',CLOSE)['cases']
    pending=set()
    checked={}
    cache={}
    world={}
    for k,jobs,old in study.inputs():
        j=jobs[0]
        need(set(data[k])==set(ribs.POLICIES))
        result={}
        for p,more in ribs.POLICIES.items():
            lines=ribs.PRIMARY+more
            site=k.split('-')[0]
            other=world.setdefault(site,j)
            need(all(np.array_equal(getattr(j,f),getattr(other,f))for f in ('xyz','tri','patch')))
            if (site,p)not in cache:
                cache[site,p]=interval(j,lines)
            record=data[k][p]
            proof=receipt(jobs,old,record,p,cache[site,p])
            if proof['state']=='unknown':
                label=k+'_'+p
                pending.add(label)
                r=close[label]
                need(r['status']=='excluded')
                arm=r['side']
                actual=io.key(j.xyz,r['field'])
                ids=np.flatnonzero(actual!=jobs[arm].target[:,2])
                known=cache[site,p][0]
                need(set(ids.tolist())<=set(j.patch.ravel().tolist())-known)
                by,info=band_finish.shifted(jobs,known,arm,r['field'])
                need(info==r['perturbation'])
                proof.update(state='excluded',supplement=True,upper=vb.disprove(by,r))
            result[p]=proof
        for less,more in [('above','horizontal'),('below','horizontal'),('horizontal','extended'),
                      ('horizontal','grid'),('vertical','grid')]:
            need(result[less]['state']!='constructed' or result[more]['state']=='constructed')
        checked[k]=result
        print(k,''.join(r["state"][0]for r in result.values()),flush=True)
    need(len(data)==len(checked)==32 and pending==set(close))
    summary={}
    for p,more in ribs.POLICIES.items():
        rows=[v[p]for v in checked.values()]
        summary[p]=dict(lines=1+len(more),
             feasible=sum(r["state"]=='constructed'for r in rows),
             resolution=sum(r.get("supplement",False) for r in rows),
             chart_rank=median(r["rank"] for r in rows),
             positions=median(r["touched"]for r in rows),
             total_mm=median(r["total_mm"] for r in rows))
    return dict(summary=summary,cases=checked)


if __name__=='__main__':
    ensure_isolated()
    data=score()
    if len(sys.argv)==2:
        save(Path(sys.argv[1]),data)
    print(data['summary'])
