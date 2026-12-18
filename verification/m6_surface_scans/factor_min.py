"""Minimize an integer lower support by min-fill elimination, with an attained assignment.

The value is a lower bound on the reading count, not a physical solution.
The optimizer here only ranges over binary labels, and all table sums are exact.
"""
from collections import defaultdict
from pathlib import Path
import math,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from observed_price import UNIT


def score(form,labels):
    value=int(form['constant'])
    for t,d in form['factors']:
        idx=0
        for h in t:
            idx=idx*2+(h in labels)
        value+=int(d[idx])
    return value


def order(tables,candidates):
    for v in candidates:
        q=set(candidates[v])
        info=sum(len(q-{h}-candidates[h])for h in q)
        yield (info,len(q),v)


def minimum(form,out=frozenset(),yes=frozenset(),depth=19):
    points=set(form['variables'])
    need(not set(yes)&set(out)and (set(yes)|set(out))<=points)
    graph={i:set()for i in sorted(points-set(yes)-set(out))}
    constant=int(form['constant'])
    parts=[]
    for t,d in form['factors']:
        need(set(t)<=points and len(t)==len(set(t)) and len(d)==2**len(t))
        ix=tuple(slice(None)if i in graph else int(i in yes)for i in t)
        block=np.array(d,dtype=object).reshape((2,)*len(t))[ix]
        ids=tuple(i for i in t if i in graph)
        if not ids:
            constant+=int(block)
            continue
        for i in ids:
            graph[i].update(set(ids)-{i})
        seq=tuple(sorted(ids))
        parts.append((seq,np.transpose(block,tuple(ids.index(i)for i in seq))))
    history=[]
    maximum=0
    total=0
    while graph:
        cost,neigh,v=min(order(parts,graph))
        need(neigh<=depth,"width exceeds the explicit table budget")
        maximum=max(maximum,neigh)
        others=graph.pop(v)
        keys=tuple(sorted(others|{v}))
        total+=2**len(keys)
        fused=np.zeros((2,)*len(keys),dtype=object)
        kept=[]
        for ids,row in parts:
            if v in ids:
                fused+=np.asarray(row,dtype=object).reshape(tuple(2 if k in ids else 1 for k in keys))
            else:
                kept.append((ids,row))
        axis=keys.index(v)
        new=tuple(k for k in keys if k!=v)
        history.append((v,new,np.argmin(fused,axis=axis)))
        if new:
            kept.append((new,fused.min(axis=axis)))
        else:
            constant+=int(fused.min())
        for i in others:
            graph[i].update(others-{i})
            graph[i].remove(v)
        parts=kept
    result=set(yes)
    for v,neighbors,bits in reversed(history):
        pos=tuple(int(k in result)for k in neighbors)
        if int(bits[pos]):
            result.add(v)
    need(score(form,result)==constant)
    return dict(integer=constant,minimum=-(-constant//UNIT),raw_labels=sorted(result),
               largest=maximum,expanded=total)
