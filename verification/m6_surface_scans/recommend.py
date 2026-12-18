"""Select at most one additional edge relation before trying alternative strokes.

Uses cap loss, an obstruction support and local normal sets only.
No queries, file access or new solutions in the ranking.
"""
from itertools import combinations
from fractions import Fraction as F
import numpy as np
import question_cuts as qc
from tie_certificate import hull_witness
from lattice import Layout,GRID
from paths import need


def gap(m,edge):
    """Smallest requested depth difference when endpoints share a common mixture."""
    a,b=edge
    xa,xb=(m.lower[i]*m.d-m.base[i][2] for i in edge)
    da,db=(m.delta[i]*m.d for i in edge)
    start=xa-xb
    end=start+da-db
    return 0. if start*end<=0 else float(F(min(abs(start),abs(end))*1000,m.unit))


def policy(m,layout,price):
    need(m.r==qc.R and not hasattr(m,'special'))
    faces=layout.receipt['equality_faces']
    scores={i:row["domain_cap"]-row["representable_cap"] for row in layout.enclosures.values()
            for i in row["ids"]}
    consequential=qc.cut(m,layout.start,price,faces)
    note=dict(areas=len(qc.union(m)),in_original_certificate=len(consequential),
              families=len(layout.enclosures),tested=[],A=None,B=None,control=None)
    naive=[]
    ranked=[]
    for s,amount in faces.items():
        f=int(s)
        tri=m.rows[f][0]
        loss=scores[tri[0]]
        if loss<=0:
            continue
        coeff={i:F(p) for i,p in zip(tri,amount)}
        edges=list(combinations(sorted(tri),2))
        _,pair=min((-abs(coeff[i]-coeff[k]),(i,k)) for i,k in edges)
        naive.append((-loss,f,pair))
        if not layout.eligible.intersection(tri):
            continue
        for e in edges:
            if e not in consequential:
                continue
            reduced=qc.Together(m.jobs,e)
            can_be_parallel=hull_witness(reduced,f) is not None
            distance=gap(m,e)
            note["tested"].append(dict(face=f,edge=list(e),parallel=can_be_parallel,
                       certified_cap_loss_mm=float(loss*1000/GRID),minimum_tied_gap_mm=distance))
            if not can_be_parallel:
                ranked.append((-loss,-distance,f,e))
    if ranked:
        _,_,f,c=min(ranked)
        note.update(B=list(c),B_face=f)
    if naive:
        _,f,c=min(naive)
        note.update(A=list(c),A_face=f)
        j=m.jobs[0]
        def pos(e):
            a,b=j.mm[list(e)]
            return (a+b)*.5,float(np.linalg.norm(b-a))
        x,span=pos(c)
        free=set(m.initial)
        tri=m.rows[f][0]
        controls=[]
        for pair in qc.union(m):
            if not set(pair)<=free or set(pair)&set(tri):
                continue
            center,length=pos(pair)
            offset=float(np.linalg.norm(center-x))
            if offset<=5.:
                controls.append((abs(length-span),offset,pair))
        if controls:
            w,d,e=min(controls)
            note.update(control=list(e),difference_mm=w,control_distance_mm=d)
    return note
