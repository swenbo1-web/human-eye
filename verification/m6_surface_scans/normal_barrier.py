"""Necessary conditions for simultaneously improving depth and every target normal."""
from collections import defaultdict
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from stroke import evaluate
from trajectory import integer_vertices, dot, chord_vectors


def edges(job,a):
    """Exact integer sign test on the three normal derivatives at the actual scalar endpoint."""
    used = np.unique(job.patch)
    p,_,current = integer_vertices(job.xyz,evaluate(job.xyz[:,2],a),used)
    q,_,target = integer_vertices(job.target,job.target[:,2],used)
    rows = []
    for f,tri in zip(job.support.tolist(),job.patch.tolist()):
        n = chord_vectors(current,tri)
        t = chord_vectors(target,tri)
        prod = dot(n,t)
        if prod<=0:
            continue
        g = [r*dot(n,n)-s*prod for r,s in zip(t,n)]
        coefs = []
        for i in tri:
            bumped = {j:current[j] for j in tri}
            x,y,z = current[i]
            bumped[i] = (x,y,z+job.sign)
            # g.n=0, so dotting directly with the bumped normal gives the derivative numerator.
            coefs.append(dot(g,chord_vectors(bumped,tri)))
        need(sum(coefs)==0)
        rows.append((f,tri,coefs))
    return rows


def propagate(job,key):
    rows = edges(job,key)
    end = evaluate(job.xyz[:,2],key)
    fixed = set(map(int,np.flatnonzero(job.locked | (job.sign*(end-job.target[:,2])>=0))))
    protected_before = len(fixed)
    layers = []
    while True:
        new = {}
        for f,ids,c in rows:
            if not any(i in fixed for i in ids) or all(i in fixed for i in ids):
                continue
            if any(i not in fixed and s>0 for i,s in zip(ids,c)):
                continue
            for i in ids:
                if i not in fixed:
                    new.setdefault(i,f)
        if not new:
            break
        layers.append({str(k):v for k,v in sorted(new.items())})
        fixed.update(new)
    return dict(forced=len(fixed)-protected_before,eligible=job.n-protected_before,
                ignored_obtuse=len(job.support)-len(rows),layers=layers,
                unresolved=sorted(set(range(job.n))-fixed))


def maxima(job,key,rows,fixed):
    """At a positive maximum M, c.d = c.(d-M). Negative coefficients can force a plateau."""
    incident = defaultdict(list)
    for f,tri,co in rows:
        for v in tri:
            incident[v].append((f,tri,co))
    remaining = sorted(set(map(int,job.free))-fixed)
    closures = {}
    unproved = []
    for v in remaining:
        equal = {v}
        queue = [v]
        steps = []
        stopped = False
        while queue and not stopped:
            i = queue.pop(0)
            for f,tri,c in incident[i]:
                if any(w not in equal and weight<0 for w,weight in zip(tri,c)):
                    continue
                added = [w for w in tri if w not in equal]
                if added:
                    queue.extend(added)
                    equal.update(added)
                    steps.append(f)
                    if fixed.intersection(added):
                        stopped=True
                        break
        if stopped:
            closures[str(v)] = steps
        else:
            unproved.append(v)
    return dict(excluded=closures,possible=unproved)


def tests(job,key):
    rows = edges(job,key)
    p = propagate(job,key)
    fixed = set(range(job.n))-set(p["unresolved"])
    m = maxima(job,key,rows,fixed)
    return p,m
