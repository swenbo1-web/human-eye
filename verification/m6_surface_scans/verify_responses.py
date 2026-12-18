"""Replay received heights and exact constraints. No acquisition, Blender or optimizer."""
from fractions import Fraction as F
from pathlib import Path
import copy,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,save,encoded,hashed,need
import response_run as rr
import response_trial as rt
import response_score as rs
import response_oracle as ro
import verify_uncertainty as vu
import verify_band as vb
import verify_reading as vr
import stroke,proof_io as io

ORACLE='a768925f7a506d0f60b023a2cbfc370cd5f8ab79ac7554cc5dae24c3c1fce3bf'


def intact(jobs,actual,partial,truth,request,ids):
    need(request['call']==truth['call']and ids==request['ids']==truth['ids'])
    count=0
    for j,t,q,x,info in zip(jobs,actual,partial,truth['answers'],request['answers'],strict=True):
        need(len(set(x['indices']))==len(x['indices'])==x['count'])
        need(x['source']==info['source']and np.array_equal(t.target[:,:2],j.target[:,:2]))
        for i in np.unique(j.patch):
            h=F(float(t.target[i,2]))
            p=F(float(j.target[i,2]))
            a=F(float(q.target[i,2]))
            need(abs(h-p)*1000<=rt.cb.EPS)
            if i in ids:
                need(round(h*2**20)==info['values'][ids.index(i)] and
                     a==F(round(h*2**20),2**20) and abs(h-a)*1000<=rt.R and
                     abs(a-p)*1000+rt.R<=rt.cb.EPS)
                count+=1
            else:
                need(p==a)
    return count


def wrong_cases(jobs,queries):
    """Test stale calls as well as parsed values with valid-looking digests."""
    sample=queries['U00']['inputs']
    new=queries['U01']['inputs']
    count=0
    for mode in range(10):
        row=copy.deepcopy(sample['values'])
        t=copy.deepcopy(sample['ticket'])
        a=row['answers']
        if mode==0:
            row=new['values']
        elif mode==1:
            row['ids'][0],row['ids'][1]=row['ids'][1],row['ids'][0]
        elif mode==2:
            a[0]['values'][0]+=1
        elif mode==3:
            a.reverse()
        elif mode==4:
            row['ids'][0]=row['ids'][1]
            t['ids']=list(row['ids'])
        elif mode==5:
            a[0]['source']=a[1]['source']
        elif mode==6:
            a[0]['values'][1]=True
        elif mode==7:
            a[0]['values'][1]+=10
        elif mode==8:
            row['authority']=True
        elif mode==9:
            a[1]['values'].pop()
        if mode>=3:
            t['payload']=hashed(encoded(row))
        try:
            rt.pending(jobs,row,t)
        except ValueError:
            count+=1
    need(count==10)
    return count


def assess(m,ids,y,proof):
    checked=vu.evidence(m,y,proof)
    lost=vr.fails(m.jobs,y,ids,rt.R)
    need(lost==bool(not proof['affected']['monotone']or not proof['affected']['feasible_normals']))
    return checked and not lost


def check_decision(m,ids,row):
    status=rt.gate(row)
    if status=='constructed':
        y,meas=vb.result_key(m,row,False)
        need(not vr.fails(m.jobs,y,ids,rt.R))
        return y,dict(status=status,action=meas)
    need(status=='excluded')
    info={}
    if row['status']=='unknown':
        row=row['adverse']
        m2,test=rt.rc.context(m.jobs,ids,rt.R,row['side'],row['field'])
        need(test==row['info'])
        for j,t in zip(m.jobs,m2.jobs,strict=True):
            for i in m.base:
                r=rt.R if i in ids else rt.cb.EPS
                need(abs(F(float(t.target[i,2]))-F(float(j.target[i,2])))*1000<=r)
        m=m2
        info['adverse']=True
    return None,dict(status=status,upper_mm=vb.disprove(m,row),**info)


def angles(jobs,y):
    """Floating magnitude only. Acceptance comes from independent integer signs."""
    bad=[]
    for j in jobs:
        z=io.endpoint(j,y)
        a=stroke.normals(j.goal,j.patch)
        b=j.mm.copy()
        b[:,2]=z*1000.
        change=stroke.angle(a,stroke.normals(b,j.patch))-stroke.angle(a,j.all_normal[j.support])
        worse=io.adverse(j,z)
        need(set(j.support[change>1.e-8].tolist())<=set(worse))
        bad.extend(float(change[i])for i in np.flatnonzero(np.isin(j.support,worse)))
    return dict(max_deg=max(bad,default=0.),worse=len(bad))


def inspect():
    jobs,prior=rt.baseline()
    source=io.unbox(HERE/'responses.json.gz',ro.HASH)
    oracle=io.unbox(HERE/'oracle.json.gz',ORACLE)['cases']
    raw=source['cases']
    ids,labels,offsets=rr.variations(jobs,source['seed'])
    refused=wrong_cases(jobs,raw)
    need(source['ids']==ids and len(rt.IDS)==6 and set(raw)==set(labels)==set(oracle))
    count=0
    records={}
    for k,d in raw.items():
        req=d['inputs']
        t=rt.pending(jobs,req['values'],req['ticket'])
        actual=rs.realized(jobs,d['truth'])
        for j,h,o in zip(jobs,actual,offsets[k],strict=True):
            z=j.target.copy()
            z[ids,2]+=np.asarray(o)*.001
            need(np.array_equal(h.target,z.astype('<f4')))
        count+=intact(jobs,actual,t,d['truth'],req['values'],rt.IDS)
        need(d['score']['index']==labels[k])
        current=d['predicted']
        m=rt.fr.reading(t,rt.IDS,rt.R)
        exact=rt.cb.Band(t,sorted(m.base))
        known,_=vb.result_key(exact,current['centers'],False)
        protected,report=check_decision(m,rt.IDS,current['intervals'])
        upper,_=vb.result_key(rt.cb.Band(actual,sorted(m.base)),oracle[k],False)
        result={'interval_status':report,'condition':labels[k]}
        for method,y in [('inherited',prior),('centers',known),('intervals',protected),('complete',upper)]:
            if y is None:
                need(method=='intervals')
                continue
            score=rs.effect(actual,y)
            if method!='complete':
                ref=d['score']['effects'][method]
                for a,b in zip(score['sides'],ref['sides']):
                    need(a['faces_worse']==b['faces_worse'] and abs(a['gain']-b['gain'])<1.e-11)
                need(score['passes']==ref['passes'])
            if method in ('inherited','centers'):
                old=current['inherited'] if method=='inherited'else current['centers']['stress']
                good=assess(m,rt.IDS,y,old['record'])
                need(old['robust']==good)
            else:
                good=True
            need(not good or score['passes'])
            result[method]=dict(robust_on_own_evidence=good,truth_qualified=score['passes'],
                   gain_mm=score['minimum_mm'],**angles(actual,y))
        records[k]=result
    need(count==192)
    labels=['inherited','centers','intervals','complete']
    return dict(cold_ticks=count,rejected_controls=refused,cases=records,methods={
        name:dict(offered=len(rows),certified=sum(q['robust_on_own_evidence']for q in rows),
                actual=sum(q['truth_qualified']for q in rows),declined=16-len(rows),
                max_deg=max(q['max_deg']for q in rows),over_degree=sum(q['max_deg']>1. for q in rows))
        for name in labels if (rows:=[r[name]for r in records.values()if name in r])})


if __name__=='__main__':
    ensure_isolated()
    rows=inspect()
    print(rows['methods'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),rows))
