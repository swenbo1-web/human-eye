"""Cold M diagnostics without a solver. Normal cone stresses are rederived here."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter,defaultdict
import sys,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,ensure_isolated,need
from lattice import GRID,integer
import information as inf,information_close as ic,extra_range as er
import lattice_audit
import verify_band as vb
import paired_stress as ps
import proof_io as io
from trajectory import dot

CLOSE='d0dc2009fafd6fe5d82cd4853dafb1cfc11d31cba760f9cf9923ffd7eb421452'


def row(m,code,f):
    tri,before,choices=m.rows[f]
    target=choices[code][0]
    a=io.chart_normal(m.base,tri)
    need(before==a and a[2]==target[2]>0 and dot(a,target)>0)
    # Tangent numerator, computed independently as two scalar products.
    pieces={}
    for i in tri:
        y={n:m.base[n]for n in tri}
        x1,x2,x3=y[i]
        y[i]=(x1,x2,x3+m.jobs[0].sign)
        w=io.chart_normal(y,tri)
        pieces[i]=dot(target,w)*dot(a,a)-dot(a,target)*dot(a,w)
    mult=math.gcd(*pieces.values())or 1
    need(sum(pieces.values())==0)
    return {i:z//mult for i,z in pieces.items()}


def independence(m,steps,groups):
    """The actual witnesses need no substitutions, locked points or rank assumptions."""
    need(len(steps)==1 and not m.parallel)
    r=steps[0]
    costs=defaultdict(int)
    for f,k,w in r['rows']:
        need(type(w)is int and w>0 and f in m.rows and type(k)is int and 0<=k<len(m.choices))
        for i,c in row(m,k,f).items():
            costs[i]+=w*c
    faces=sorted(set(f for f,k,w in r['rows']))
    need(faces==r['forced']and set(costs)<=set(m.initial)and not any(costs.values()))
    chunks=ps.combine([m.rows[f][0] for f in faces])
    need(len(chunks)==1 and len(chunks[0])==5)
    tied=set(chunks[0])
    auto=[]
    for f,(tri,n,t)in m.rows.items():
        remains=set(tri)-tied
        if len(remains)!=1:
            continue
        i=next(iter(remains))
        slopes=[row(m,k,f)[i]for k in range(len(t))if dot(n,t[k][0])>0]
        if slopes and min(slopes)<=0<=max(slopes):
            auto.append((i,f))
    need(len(auto)==r['propagated']==1)
    for i,f in auto:
        tied.add(i)
    need(len(groups)==1 and sorted(tied)==groups[0]['nodes']and len(tied)==6)
    for f in faces+[p for i,p in auto]:
        m.parallel[f]=True
    top=math.floor(min(m.vertex[i]for i in tied)*GRID/1000)
    j=m.jobs[0]
    offsets=[j.sign*integer(j.xyz[i,2])for i in tied]
    cap,count=lattice_audit.scan(offsets,top)
    need(1000*cap/GRID==groups[0]['max_stored_mm'])
    # Also check that the derivative certificate agrees with the two old views of the closure.
    need(r['active']==len(m.closure()['remaining'])and r['remaining']==r['active']-5)
    return dict(common=sorted(tied),maximum_mm=1000*cap/GRID,interval_visits=count,
                support=faces,dependence=len(r['rows']),extension=auto)


def inclusion(m,truth,nodes,scope):
    requested=set(nodes)
    j=truth[0]
    for side,(p,t)in enumerate(zip(m.jobs,truth,strict=True)):
        for i in m.base:
            value=F(float(t.target[i,2]))
            mid=F(float(p.target[i,2]))
            new=F(round(value*2**20),2**20)
            r=F(1000*m.pulses[i],m.unit)
            need(abs(value-mid)*1000<=r)
            if scope=='whole'and i not in requested:
                need(abs(new-mid)*1000+inf.rt.R<=r)
            if i not in requested:
                need(r==inf.rt.cb.EPS)
            elif scope=='exact_addresses':
                need(value==mid and r==0)
            else:
                need(new==mid and r==inf.rt.R)
            need(F(m.nominal[side][i],m.unit)==mid)
    need(all(i in nodes for i in j.free if i in set(inf.choices(m.jobs))and scope=='whole'))


def check_upper(m,truth,raw):
    for p,t in zip(m.jobs,truth,strict=True):
        for i in m.base:
            h=F(float(t.target[i,2]))
            center=F(round(h*2**20),2**20)
            gap=F(float(p.target[i,2]))-center
            r=F(1000*m.pulses[i],m.unit)
            need(abs(gap)*1000+r<=inf.rt.R and abs(F(float(p.target[i,2]))-h)*1000<=r)
    return vb.disprove(m,raw)


def proof(m,body,truth,stress=None,groups=None):
    notes={}
    if stress:
        notes['independent_stress']=independence(m,stress,groups)
        bound=inf.rt.cb.dual(m,body['price'])
        need(body['status']=='excluded'and bound==body['upper']and bound['upper_mm']<=.021)
        return dict(status='excluded',upper_mm=bound['upper_mm'],**notes)
    if body['status']=='excluded':
        return dict(status='excluded',upper_mm=vb.disprove(m,body))
    y,info=vb.result_key(m,body,False)
    test=inf.vm.real(y,truth,body,dict(status='constructed'))
    test.update(info)
    return test


def inspect():
    a,b=inf.vm.inputs()
    details=ic.previous()
    extra=io.unbox(HERE/'stress_field.json.gz',CLOSE)
    need(extra['prior']==ic.LIMIT)
    more=extra['checks']
    distinctions=defaultdict(Counter)
    rows={}
    all_reads=0
    for k in a['ordered']:
        j,t=inf.setup(a,b,k)
        base=b['scores'][k]['perfect']
        res={}
        for info in b['cases'][k]['arms'].values():
            for step in info:
                if 'response'not in step:
                    continue
                req=step['response']
                nodes=req['ticket']['ids']
                higher=inf.read_at(j,t,nodes)
                for y,v in zip(higher,req['values']['answers'],strict=True):
                    need([int(y.target[i,2]*2**20)for i in nodes]==v['values'])
                    all_reads+=len(nodes)
        if base['status']=='excluded':
            need(k not in details)
            res['ideal']=inf.vm.oracle(t,base)
            need(res['ideal']['status']=='excluded')
            # The actual raw targets are feasible in every observation box.
            for g in range(2):
                for i in np.unique(t[g].patch).tolist():
                    h=F(float(t[g].target[i,2]))
                    need(abs(h-F(float(j[g].target[i,2])))*1000<=inf.rt.cb.EPS)
                    need(abs(h-F(round(h*2**20),2**20))*1000<=inf.rt.R)
            for r in inf.SCOPES:
                res[r]=dict(status='excluded',by='actual exact reference')
        else:
            for r in ['ideal',*inf.SCOPES]:
                if r=='ideal':
                    m=ic.benchmark(j,t,r)
                    row=base
                else:
                    ids,m=er.corrected(j,t,r)
                    rec=details[k][r]
                    need(ids==rec['ids'])
                    inclusion(m,t,ids,r)
                    row=rec['result']
                if row['status']=='unknown':
                    e=more[k][r]
                    res[r]=proof(m,e['proof'],t,e['stress'],e['groups'])
                elif r=='whole'and row['status']=='excluded':
                    # A superset exclusion would be insufficient. Re-test the same prices
                    # on a subset where the fixed, unregistered corners are exact.
                    included=dict(row,upper=more[k]['included_set'])
                    res[r]=dict(status='excluded',upper_mm=check_upper(ic.inner_error_box(j,t),t,included))
                else:
                    res[r]=proof(m,row,t)
                if r!='ideal':
                    res[r]['nodes']=len(ids)
            if res['addresses']['status']=='constructed':
                need(all(q['status']=='constructed'for q in res.values()))
        for key,record in res.items():
            distinctions[key][record['status']]+=1
        rows[k]=res
    return dict(decisions=dict(distinctions),scalar_heights=all_reads,cases=rows)


if __name__=='__main__':
    ensure_isolated()
    q=inspect()
    print(q['decisions'],q['scalar_heights'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),q))
