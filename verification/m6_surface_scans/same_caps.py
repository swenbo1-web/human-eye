"""Counterfactual dose matching. All three constraints apply to the evaluated endpoint.

No scoring values used by this proposer. The actual target is supplied only to
the separate retrospective cap certificate in future_bound / gap_replay.
"""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import future_bound as fb
import prospect_protocol as pc
import pack

tr=fb.tr
cb=fb.az.cb
ag=fb.ag
rt=pc.ps.rt


def optimize(m,layout,ids,margins,sides,key):
    budget=fb.caps(m,key)
    j=m.jobs[0]
    peak,amount,sweep=map(float,budget)
    need(peak>0 and amount>0 and sweep>0)
    cuts=tr.Cuts(m,ids,sides,margins)
    P,hi=layout.columns(ids,True)
    margin=max(1.e-5,5.*np.finfo(np.float32).eps*
               max(abs(j.mm[ids,2]).max(initial=0.)+peak,1.))
    upper=np.maximum(0.,np.minimum(hi,peak-margin))
    probes=[np.zeros(len(ids))]
    weights=j.volume_weights[ids]
    reserve=np.array([amount-len(ids)*margin,sweep-weights.sum()*margin])
    need(reserve.min()>0.)
    for count in range(50):
        A,b,top=cuts.problem()
        limits=(np.vstack((A,np.ones(len(ids)),weights)),np.r_[b,reserve],top)
        x,value,dual,goal=tr.constrained(m.jobs,ids,limits,probes,P,upper)
        g,k=ag.scoring(j,ids,x)
        if not cuts.separate(x)and g@x+k>value-1.e-8:
            break
        probes.append(x)
    y=tr.inner_key(m.jobs,ids,x)
    return layout.encoded(ids,y)


def propose(m,key,sides):
    allowed=set(m.closure()['remaining'])
    layout=cb.Strict(m)
    log=[]
    margins={}
    for _ in range(6):
        allowed=layout.allowed(allowed)
        if not allowed:
            break
        indices=np.array(sorted(allowed),dtype=int)
        row=dict(still_allowed=len(allowed),offsets=len(margins))
        log.append(row)
        try:
            y=optimize(m,layout,indices,margins,sides,key)
        except (ArithmeticError,ValueError)as e:
            row.update(reason=str(e))
            if not margins:
                break
            for f,k in margins:
                allowed.difference_update(m.rows[f][0])
            margins={}
            continue
        issue=m.violations(y)
        row['bad']=issue
        if not issue:
            return y,log
        for f,k in issue:
            t=m.rows[f][2][k][0]
            index=next(c for c,entry in enumerate(m.rows[f][2])if entry[0]==t)
            if (f,index) in margins:
                allowed.difference_update(m.rows[f][0])
            margins[f,index]=2.e-7
    return None,log


def obtain(j,replies,limit,current,sides=512):
    begin=time.perf_counter()
    tube=pc.ps.model(j,replies)
    result=dict(steps=[],sides=sides,status='unknown')
    y,record=propose(tube,limit,sides)
    result['steps']=record
    if y is not None and np.any(j.motion(y)):
        params=fb.caps(tube,limit)
        spent=fb.caps(tube,y)
        details=ag.state(tube.jobs,y)
        result['key']=pack.change(j,y)
        result['caps_ok']=all(x<=t for x,t in zip(spent,params))
        result['nominal']=details['minimum_gain_mm']
        result['shape']=details['verified']
        if result['caps_ok']and details['verified']:
            result['proof']=rt.u.record(tube,y)
            if result['proof'].get('proved'):
                result['visibility']=rt.u.approval(tube,y,current)
                if result['visibility']['ok']:
                    result['status']='constructed'
    result['seconds']=time.perf_counter()-begin
    return result
