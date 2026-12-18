"""Blinded P. Independent numerical and protocol checks without a solver or a running host."""
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction as F
import sys,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,read,hashed,encoded
import prospect_protocol as pc
import proof_io as io
import response_score as rs
import early_verify as ev

CHARTS='00a02fac286b5c9486752152c33a78fe65a63b3d6425137c665d42ce04404768'
ALPHA=1<<20


def inputs(sha,folder=HERE):
    a=io.unbox(HERE/'prospect.json.gz',CHARTS)
    data=io.unbox(folder/'prospect_evidence.json.gz',sha)
    need(data['charts']['sha256']==CHARTS)
    need(set(a['ordered'])==set(data['source'])==set(data['actual'])==set(data['histories']))
    return a,data


def truth(data,k,j):
    actual=data['actual'][k]
    note=actual['answers'][0]
    need(len(actual['answers'])==1 and note['source']==data['source'][k])
    t=rs.realized((j,),actual)[0]
    # Reconstruct all expected values, including every constant outside the patch.
    x=j.target[:,2].copy()
    mask=np.where(j.moving & (j.demand>.04))[0].tolist()
    for i in mask:
        msg=(data['salt']+'/'+k+'/0/'+str(i)).encode('ascii')
        amount=.006 if int(hashed(msg)[:2],16)&1 else -.006
        x[i]=np.float32(x[i]+amount*.001)
    need(np.array_equal(t.target[:,2],x))
    need(note['indices']==np.flatnonzero(x!=j.target[:,2]).tolist()and note['count']==len(note['indices']))
    need(np.max(np.abs(t.target-j.target))*1000<.00601)
    return t


def admissible(j):
    ids=sorted(set(int(i)for f in j.actual_faces for i in j.tri[f]if j.moving[i]and j.demand[i]>.03))
    loc=lambda i:float(np.linalg.norm(j.mm[i,:2]))
    return sorted(ids,key=lambda i:(loc(i),i))[:16]


def account(a):
    records=read(HERE/'prospect_final.json')
    need(len(records)==22 and sum('sha256'in r for r in records)==15)
    sites=a['statuses']
    need(len(sites)==66)
    sessions=Counter()
    controls=Counter()
    choices=[]
    traffic=Counter()
    for source,r in enumerate(records,1):
        for m in (1,2,3):
            name=f'P{m}{source%10}{source//10}v'
            q=sites[name]
            wire=q['wire']
            if wire:
                need(wire['unchanged']and wire['writes']==0)
                traffic.update(wire['calls'])
            sessions[q['stage']+'_'+q['status']]+=1
            if 'sha256'not in r:
                need(q['stage']=='preparation')
            if q['status']=='issued':
                need(wire['calls']=={'m4':2,'m6':10})
                for t in ('base','split','smooth'):
                    entry=q['entries'][t]
                    controls[entry.get('reason',entry['status'])]+=1
                    if entry['status']=='candidate':
                        choices.append(name+'-'+t)
            else:
                need(not q['entries'])
                controls[q['status']]+=3
    need(choices==a['ordered']and len(choices)==42 and sum(controls.values())==198)
    return dict(sessions=sessions,intents=controls,calls=traffic)


def series(k,a,data,arm,j,t,known,used):
    near=admissible(j)
    need(near==pc.window(j)and len(near)==16)
    h=data['histories'][k][arm]
    arms=data['measurements']
    history=[]
    unasked=[]
    old={}
    points=[]
    order_cost=0.
    checks=0.
    for n,id in enumerate(h):
        used.add(id)
        record=arms[id]
        test=record['evidence']
        need(record['window']==near)
        need(record['stream']==('_'if not n else arm))
        need(record['step']==(0,1,4,16)[n]and len(record['history'])==n)
        if n:
            need(history==record['history'][:-1])
            ticket=record['history'][-1]
            history.append(ticket)
            ctx=ticket['context']
            need(ctx['call']not in known and ctx['ids']==unasked)
            known.add(ctx['call'])
            for i,v in zip(unasked,ticket['values']['answers'][0]['values'],strict=True):
                exact=F(float(t.target[i,2]))*ALPHA
                need(type(v)is int and v==round(exact) and abs(v-exact)<=F(1,2))
                old[i]=v
        check=pc.replies(j,k,arm,data['source'][k],history)
        need(check==old and list(old.items())==[tuple(x)for x in record['prior_heights']])
        r=ev.geometric(j,t,old,test)
        result=r['status']
        need(result==test['status'])
        points.append(dict(size=len(old),**r))
        checks+=test['elapsed_s']
        step=record['actions'][arm]
        if step['decision']=='ask':
            need(result!='constructed' and n<len(h)-1)
            unasked=ev.selection(j,near,arm,old,step['plan'])
            order_cost+=step['plan']['seconds']
        else:
            need(n==len(h)-1)
            if result=='constructed':
                need(step['decision']=='stop_with_witness')
            elif step['decision']=='end_of_envelope':
                need(len(old)==16)
            else:
                need(step['decision']=='error_stop')
    return dict(stages=points,read=len(old),ids=list(old),selector=order_cost,check=checks,
            solved=points[-1]['status']=='constructed',final=points[-1]['status'])


def tally(a,data,arms,arm):
    f=[x[arm]for x in arms.values()]
    log=data['events'][arm]
    lookup=Counter()
    for k,item in arms.items():
        for l in item[arm]['stages']:
            lookup[(l['size'],l['status'])]+=1
    count=sum(r['read']for r in f)
    need(sum(e['reads']for e in log)==count)
    open_names=set(a['ordered'])
    for n,rec in enumerate(log):
        need(set(rec['cases'])==open_names)
        horizon=rec['step']
        need(horizon==(0,1,4,16)[n])
        need(rec['reads']==(0,1,3,12)[n]*len(open_names))
        open_names={k for k in open_names if len(arms[k][arm]['stages'])>n+1}
    need(not open_names)
    return dict(counts={str(k):d for k,d in sorted(lookup.items())},read=count,
            incoming=sum(len(e['cases'])for e in log[1:]),
            assess_s=sum(e['check']for e in f),
            select_s=sum(e['selector']for e in f),
            worker_s=sum(x['worker']for x in log[1:]),
            cold_s=sum(x['cold']for x in log[1:]),
            common_s=log[0]['worker'],
            complete=Counter(s['final']for s in f),
            by={str(n):sum(s['solved']and s['read']<=n for s in f)for n in (0,1,4,16)})


def inspect(a,data):
    account_raw=account(a)
    used=set()
    known=set()
    rows={}
    different=[]
    advances=[]
    losses=[]
    for k in a['ordered']:
        j=pc.job(a,k)
        t=truth(data,k,j)
        need(set(data['histories'][k])=={'C','H'})
        rows[k]=r={arm:series(k,a,data,arm,j,t,known,used)for arm in pc.ARMS}
        c,h=r['C'],r['H']
        if c['read']==h['read']==16:
            need(set(c['ids'])==set(h['ids']))
            need(c['final']==h['final'])
            if c['solved']:
                need(c['stages'][-1]['key']==h['stages'][-1]['key'])
        if c['solved']!=h['solved']:
            need('excluded'not in (c['final'],h['final']))
            different.append(k)
        if h['read']<c['read']:
            advances.append(k)
        elif h['read']>c['read']:
            losses.append(k)
    need(used==set(data['measurements']))
    counters={s:tally(a,data,rows,s)for s in pc.ARMS}
    need(len(known)==sum(o['incoming']for o in counters.values()))
    return dict(planned=account_raw,raw=data['protected']['sha256'],cases=rows,totals=counters,
                earlier=advances,later=losses,different=different)
