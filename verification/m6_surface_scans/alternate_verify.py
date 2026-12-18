"""Verify W separately. Neither solver calls nor access to the raw scene is needed."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import time,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,read,save,need,ensure_isolated
import alternate_claim as ac
import audit_fast
import later_verify as lv
import prospect_names
from later_verify import io,ev,pc


def verify_series(k,j,t,source,approved,raw,unique,logs):
    history=raw['histories'][k]
    intended=[]
    old={}
    prior=[]
    timeline=[]
    cost=select=0.
    need(0<len(history)<=4)
    for n,name in enumerate(history):
        need(name not in logs)
        logs.add(name)
        test=raw['measurements'][name]
        need(test['stream']==('H'if n else '_') and test['step']==lv.STEP[n])
        need(test['window']==approved and len(test['history'])==n)
        if n:
            request=test['history'][-1]
            code=request['context']['call']
            need(code not in unique)
            unique.add(code)
            expected=pc.message(code,k,'H',len(old)+len(intended),source,list(old),intended)
            need(request['context']==expected)
            values=pc.verify_reply(request)
            need(0<len(intended)==len(values))
            for i,z in zip(intended,values,strict=True):
                need(i not in old and i in approved and type(z)is int)
                truth=F(float(t.target[i,2]))*lv.ALPHA
                need(round(truth)==z and abs(truth-z)<=F(1,2))
                need(z in pc.ps.alphabet(j,i))
                old[i]=z
            prior.append(request)
        need(prior==test['history']and list(old.items())==[tuple(q)for q in test['prior_heights']])
        need(len(old)==min(lv.STEP[n],len(approved)))
        outcome=ev.geometric(j,t,old,test['evidence'])
        flag=outcome['status']
        need(flag==test['evidence']['status']and (n or flag!='constructed'))
        nxt=test['actions']['H']
        timeline.append(dict(size=len(old),**outcome))
        cost+=test['evidence']['elapsed_s']
        if nxt['decision']=='ask':
            need(n+1<len(history)and flag!='constructed')
            intended=ev.selection(j,approved,'H',old,nxt['plan'])
            select+=nxt['plan']['seconds']
        else:
            need(n+1==len(history))
            if flag=='constructed':
                need(nxt['decision']=='stop_with_witness')
            elif nxt['decision']=='end_of_envelope':
                need(len(approved)==len(old))
            else:
                need(nxt['decision']=='error_stop')
    return dict(stages=timeline,read=len(old),ids=list(old),solved=flag=='constructed',final=flag,check=cost,selector=select)


def inspect(root,chart,fast,scores,forecasts,actual):
    prospect_names.install()
    a=io.unbox(root/'later.json.gz',chart)
    x=audit_fast.unpack(root/'later_fast.json.gz',fast)
    d=io.unbox(root/'later_evidence.json.gz',scores)
    b=io.unbox(root/'alternate.json.gz',forecasts)
    w=io.unbox(root/'alternate_evidence.json.gz',actual)
    need(b['chart']==w['chart']==chart==x['chart']==d['charts']['sha256'])
    need(b['screen']==fast==d['gate']['sha256'])
    need(w['plan']==forecasts and w['main']==d['protected'] and w['after']==d['opened'])
    need(len(w['timeline'])==6 and all(v<u for v,u in zip(w['timeline'],w['timeline'][1:])))
    need(set(b['cases'])==set(x['stopped']))
    accepted={}
    rows={}
    screening={}
    unique=set()
    for r in d['measurements'].values():
        for u in r['history']:
            unique.add(u['context']['call'])
    n0=len(unique)
    logs=set()
    for k in x['stopped']:
        j=pc.job(a,k)
        t=lv.truth(d,k,j)
        rec=b['cases'][k]
        initial=x['records'][k]
        need(initial['outcome']==ac.screen_gate.SKIP)
        if 'failed'in rec['plan']:
            need(rec['checked']==dict(proposed=None,failure=rec['plan']['failed']))
        else:
            need(ac.verify(j,initial,rec['plan'])==rec['checked'])
        near=rec['checked']['proposed']
        screening[k]=rec['checked']
        if near is not None:
            need(not set(near)-set(ac.admissible(j))and len(near)==len(lv.admissible(j)))
            accepted[k]=near
            rows[k]=verify_series(k,j,t,d['source'][k],near,w,unique,logs)
    need(set(w['histories'])==set(rows)==set(accepted))
    need(logs==set(w['measurements']))
    cnt=0
    for step,page in enumerate(w['events']):
        here={k for k,r in rows.items()if len(r['stages'])>step}
        need(page['step']==lv.STEP[step] and here==set(page['keys']))
        prior=lv.STEP[max(0,step-1)]
        need(page['scalars']==sum(rows[k]['stages'][step]['size']-prior for k in here))
        if step:
            cnt+=len(here)
    need(cnt==len(unique)-n0==sum(len(r['stages'])-1 for r in rows.values()))
    clock=dict(cold_s=sum(q.get('cold_s',0)for q in w['events']),
               worker_s=sum(q['worker_s']for q in w['events']),actual_s=w['elapsed_s'],
               proposal_s=b['elapsed_s'],total_s=b['elapsed_s']+w['elapsed_s'])
    count=dict(scalars=sum(r['read']for r in rows.values()),cold_opens=cnt,solves=len(logs),
             total=len(screening),selected=len(rows),by={str(n):sum(
                r['solved']and r['read']<=n for r in rows.values())for n in lv.STEP})
    return dict(chart=chart,fast=fast,original=scores,proposals=forecasts,new_measurements=actual,
           clocks=clock,totals=count,cases=rows,screening=screening)


if __name__=='__main__':
    ensure_isolated()
    p=inspect(HERE,*sys.argv[1:6])
    print(p['totals'],p['clocks'])
    if len(sys.argv)>6:
        print(save(Path(sys.argv[6]),p))
