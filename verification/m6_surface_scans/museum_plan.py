"""Prospective M policy. Only nominal surfaces, previous readouts and current may enter."""
from pathlib import Path
from fractions import Fraction as F
import time,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import response_trial as rt
import height_proof as hp
import next_read as nr


ARMS=('C','D','B','R')
FIRST=8
LIMIT=16
ROUND=rt.R
PERIOD=1<<20


def location(jobs,arm,reply=None):
    """No accepted external path or argument controls either fixed number."""
    start=time.perf_counter()
    need(arm in ARMS and (reply is None or arm=='R'))
    if reply is None:
        measured=[]
        context=jobs
    else:
        measured=reply['ticket']['ids']
        need(len(measured)==FIRST)
        context=rt.pending(jobs,reply['values'],reply['ticket'])
    a,b=context
    need(np.array_equal(a.support,b.support) and np.array_equal(a.moving,b.moving)and
         np.array_equal(a.locked,b.locked)and np.array_equal(a.tri,b.tri))
    available=nr.ranks(context,measured)
    ids=available['nearest']
    cap=FIRST if arm=='R'else LIMIT
    quota=min(cap,len(ids))
    if quota==0:
        return dict(status='no_question')
    if arm in ('C','D')or quota==len(ids):
        proposal=dict(top=available['largest'if arm=='D'else'nearest'][:quota])
    else:
        proposal=nr.pick(context,measured,quota)
        need(not any('abort'in s for s in proposal['trace']),'incomplete selection')
    new=proposal['top']
    need(len(set(new))==len(new)==quota and set(new)<=set(ids))
    expression=measured+new
    need(len(expression)<=LIMIT)
    return dict(arm=arm,round=1 if reply is None else 2,status='proposed',
                ids=expression,batch=quota,seconds=time.perf_counter()-start,plan=proposal,
                count_protected=sum(int(a.protected[h])for h in expression),
                count_immobile=sum(int(a.locked[h])for h in expression))


def qualified(jobs,reply):
    if reply is None:
        return (),jobs
    ids=reply['ticket']['ids']
    need(0<len(ids)<=LIMIT and len(ids)==len(set(ids)))
    need(set(ids)<=set(nr.available(jobs,[])))
    return ids,rt.pending(jobs,reply['values'],reply['ticket'])


def decide(jobs,reply,current):
    start=time.perf_counter()
    ids,measured=qualified(jobs,reply)
    raw=rt.replan(measured,list(ids),current)
    result=dict(status=rt.gate(raw),row=raw,locations=list(ids))
    if result['status']=='unknown'and 'key'in raw:
        m=rt.fr.reading(measured,list(ids),ROUND)
        record=hp.tighten(m,raw,current,ROUND)
        result.update(status=record['status'],supplement=record)
    result.update(seconds=time.perf_counter()-start)
    return result


def perturb(jobs,seed,name):
    from hashlib import sha256
    need(len(seed)==64 and type(name)is str)
    a,b=jobs
    ids=np.flatnonzero((np.minimum(a.demand,b.demand)>.04)&a.moving&b.moving).tolist()
    fields=[]
    for side in range(2):
        z=[]
        for i in ids:
            msg=f'{seed}/{name}/{side}/{i}'.encode('ascii')
            z.append(.006 if sha256(msg).digest()[0]&1 else -.006)
        fields.append(z)
    return ids,fields


def oracle(truth,view):
    vertices=sorted(set(truth[0].patch.ravel().tolist()))
    m=rt.cb.Band(truth,vertices)
    return rt.br.attempt(m,view,512)
