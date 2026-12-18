"""Frozen P numerical contract. No Blender API and no input for a second intention.

The profile reports the need for another measurement only. It cannot confer
editing rights. Never use an order score to authorize a movement.
"""
from pathlib import Path
from fractions import Fraction as F
import sys,time,hashlib
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,encoded,hashed
import pivot_scan as ps
import early
import proof_io as io

ARMS=('C','H')
MAXIMUM=16


def job(snapshot,key):
    name,tag=key.split('-')
    need(key in snapshot['ordered']and tag in ('base','split','smooth'))
    return io.parse(snapshot['worlds'][name],tag)


def shifts(j,salt,name):
    need(type(salt)is str and len(salt)==64)
    ids=np.flatnonzero((j.demand>.04)&j.moving).tolist()
    signs=[]
    for i in ids:
        code=f'{salt}/{name}/0/{i}'.encode('ascii')
        signs.append(.006 if hashlib.sha256(code).digest()[0]&1 else -.006)
    return ids,signs


def window(j):
    return ps.ic.mp.nr.ranks((j,j),[])['nearest'][:MAXIMUM]


def message(call,key,arm,step,source,previous,ids):
    need(type(call)is str and len(call)==32 and arm in ARMS)
    need(0<step<=MAXIMUM and len(previous)+len(ids)==step)
    need(len(set(previous)|set(ids))==step and ids)
    need(not previous or len(previous)in (1,4))
    return dict(call=call,case=key,stream=arm,step=step,source=source,previous=previous,ids=ids)


def verify_reply(ticket):
    ctx=ticket['context']
    resp=ticket['values']
    need(message(**ctx)==ctx and set(ticket)=={'context','values','payload'})
    need(ticket['payload']==hashed(encoded([ctx,resp])))
    need(set(resp)=={'call','ids','answers'}and resp['call']==ctx['call'] and resp['ids']==ctx['ids'])
    need(type(resp['answers'])is list and len(resp['answers'])==1)
    values=resp['answers'][0]
    need(set(values)=={'side','source','values'} and values['source']==ctx['source'])
    need(type(values['side'])is int and values['side']==0)
    return values['values']


def replies(j,case,arm,source,history):
    need(type(source)is str and len(source)==64)
    answers={}
    calls=set()
    near=window(j)
    for ticket in history:
        values=verify_reply(ticket)
        ctx=ticket['context']
        need(ctx['case']==case and ctx['stream']==arm and ctx['source']==source)
        need(ctx['call']not in calls and ctx['previous']==list(answers))
        calls.add(ctx['call'])
        n=len(answers)
        need(n in (0,1,4)and n<len(near))
        need(ctx['step']==min(len(near),next(t for t in early.STAGES if t>n)))
        need(type(values)is list and len(values)==len(ctx['ids']))
        for i,t in zip(ctx['ids'],values,strict=True):
            need(type(i)is int and i in near and type(t)is int and t in ps.alphabet(j,i))
            answers[i]=t
    return answers


def assess(j,answers,current):
    return ps.test(j,dict(sorted(answers.items())),current,sides=512)


def proceed(j,answers,arm,status):
    need(status in ('constructed','unknown','excluded'))
    if status=='constructed':
        return dict(decision='stop_with_witness')
    if len(answers)==len(window(j)):
        return dict(decision='end_of_envelope')
    return dict(decision='ask',plan=early.decision(j,window(j),answers,arm))
