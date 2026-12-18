"""Independent X. Independent numerical and protocol checks without a solver or a running host."""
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

from paths import pin,save,verify,ensure_isolated
import audit_fast
import prospect_names

ALPHA=1<<20
METHODS=('C','H','Z')
STEP=(0,1,4,16)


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
    records=read(HERE/'later_final.json')
    need(len(records)==36)
    sites=a['statuses']
    need(len(sites)==108)
    sessions=Counter()
    controls=Counter()
    choices=[]
    traffic=Counter()
    for source,r in enumerate(records,1):
        for m in (1,2,3):
            name=f'X{m}{source%10}{source//10}v'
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
    need(choices==a['ordered']and len(set(choices))==len(choices) and sum(controls.values())==324)
    return dict(sessions=sessions,intents=controls,calls=traffic)


def series(k,a,data,code,j,t,known,used):
    arm="H"if code=="Z"else code
    near=admissible(j)
    need(near==pc.window(j)and len(near)<=16)
    h=data['histories'][k][code]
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
                need(len(old)==len(near))
            else:
                need(step['decision']=='error_stop')
    return dict(stages=points,read=len(old),ids=list(old),selector=order_cost,check=checks,
            solved=points[-1]['status']=='constructed',final=points[-1]['status'])


def tally(data,rows,code,gate):
    seq=data['events'][code]
    all0={k for k,w in rows.items()if code in w}
    stages=all0
    flow=0
    actual=[p for p in data['sequence'] if p['code']in (('CH',code) if code!='Z' else ('Z',))]
    need([m['step']for m in actual]==list(STEP))
    timed=0
    for m in actual:
        if m['receipt']:
            timed+=1
            need(m['receipt']==seq[timed-1]['evidence'])
    need(timed==len(seq))
    for pos,page in enumerate(seq):
        need(page['step']==STEP[pos]and stages==set(page['cases']))
        if pos>0:
            flow+=len(stages)
        cost=sum(rows[k][code]['stages'][pos]['size']-(rows[k][code]['stages'][pos-1]['size']if pos else 0)for k in stages)
        need(page['reads']==cost)
        stages={k for k in stages if len(rows[k][code]['stages'])>pos+1}
    need(not stages)
    report=[r[code]for r in rows.values()if code in r]
    states=Counter(r['final']for r in report)
    clock=gate['screen_and_replay_s']if code=='Z'else 0
    total=clock+sum(p['seconds']for p in actual)
    return dict(start=len(all0),final=states,scalars=sum(s['read']for s in report),reads=flow,
                by={str(n):sum(x['solved']and x['read']<=n for x in report) for n in STEP},
                plan_s=sum(s['selector']for s in report),assess_s=sum(s['check']for s in report),
                gate_s=clock,audit_s=data['audit_s']if code=='Z'else 0,
                cold_s=sum(e.get('cold',0)for e in seq),
                worker_s=sum(e['worker']for e in seq),observed_s=total,
                with_audit_s=total+(data['audit_s']if code=='Z'else 0))


def inspect(chart,sha,f,h,scores,digest):
    prospect_names.install()
    a=io.unbox(chart,sha)
    data=io.unbox(scores,digest)
    gate=audit_fast.unpack(f,h)
    need(data['gate']['sha256']==h and data['charts']['sha256']==sha)
    need(set(a['ordered'])==set(data['histories'])==set(data['actual'])==set(data['source']))
    need([m['code']for m in data['sequence']]==['CH','Z','H','Z','C','Z','H','C','C','H','Z'])
    check=audit_fast.check(chart,sha,f,h)
    planned=account(a)
    stop=set(check['bounds_pm'])
    rows={}
    used=set()
    history=set()
    totals={}
    order_match={}
    for k in a['ordered']:
        j=pc.job(a,k)
        t=truth(data,k,j)
        codes=METHODS[:2] if k in stop else METHODS
        need(set(data['histories'][k])==set(codes))
        rec={code:series(k,a,data,code,j,t,history,used) for code in codes}
        rows[k]=rec
        c,u=rec['C'],rec['H']
        if u['read']==c['read']==len(pc.window(j)):
            need(set(c['ids'])==set(u['ids'])and u['final']==c['final'])
            if c['solved']:
                need(c['stages'][-1]['key']==u['stages'][-1]['key'])
        if k in stop:
            need(not c['solved'] and not u['solved'],'false stop '+k)
        else:
            z=rec['Z']
            def stable(v):
                return {i:s for i,s in v.items() if i not in ('selector','check')}
            need(stable(z)==stable(u),'different H and Z '+k)
            for t1,t2 in zip(data['histories'][k]['Z'],data['histories'][k]['H'],strict=True):
                one,two=[data['measurements'][t]for t in [t1,t2]]
                need(one['prior_heights']==two['prior_heights'])
                if one['history']:
                    need(one['history'][-1]['context']['call']!=two['history'][-1]['context']['call'])
            order_match[k]=len(z['stages'])
    need(used==set(data['measurements']))
    for code in METHODS:
        totals[code]=tally(data,rows,code,gate)
    need(len(history)==sum(v['reads']for v in totals.values()))
    n,H1,Z1=totals.values()
    need(H1['scalars']-Z1['scalars']==sum(rows[k]['H']['read']for k in stop))
    need(H1['by']==Z1['by'])
    return dict(chart=sha,scores=digest,fast=h,proof=check,planned=planned,totals=totals,
                cases=rows,matches=order_match,verified=len(used),
                raw=data['protected']['sha256'],questions=len(history),joint_s=data['wall_s'])


if __name__=='__main__':
    ensure_isolated()
    names=sys.argv[1:]
    a,b,c,d,e,f=names[:6]
    results=inspect(Path(a),b,Path(c),d,Path(e),f)
    print(results['totals'],results['planned'],flush=True)
    if len(names)>6:
        print(save(Path(names[6]),results))
