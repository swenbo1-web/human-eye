"""Retry a blocked numerical move by protecting the vertices of the
violating faces. The original candidate and actual rejection remain visible.
"""
from surface import K,IN,U
from patch import must
import stroke as s
import math


def proposal(points,initial,limits,desired,goals,n,d):
    rounded={}
    for p,w in desired.items():
        h=points[p][2]
        value=s.rounded(h,n*w,d)
        if value!=h:
            rounded[p]=value-h
    retained=list(rounded)
    history=[]
    while retained:
        move={p:rounded[p]for p in retained}
        changed=dict(points)
        for p,v in move.items():
            x,y,h=points[p]
            must((v>0 and h+v<=limits[p][0])or(v<0 and h+v>=limits[p][1]))
            changed[p]=x,y,h+v
        new=initial.copy()
        blocked=set()
        failures=[]
        for i in s.ACTIVE:
            t=s.TRI[i]
            if not any(p in move for p in t):
                continue
            new[i]=s.raw(*(changed[p]for p in t))
            if new[i]!=initial[i]and not s.cosine_ok(initial[i],new[i],goals[i]):
                failures.append(i)
                blocked.update(t)
        if not blocked:
            break
        history.append(failures)
        shorter=[p for p in retained if p not in blocked]
        must(len(shorter)<len(retained))
        retained=shorter
    proof=dict(scale=[n,d],protected_by=history)
    if not retained:
        return dict(**proof,status='locked')
    ok,(upper,gain,weight)=s.gain_bound(points,move,initial,limits)
    if not ok:
        return dict(**proof,status='area')
    for a,b in s.PAIRS:
        if new[a]==initial[a]and new[b]==initial[b]:
            continue
        if not s.fold_path(initial[a],initial[b],new[a],new[b]):
            return dict(**proof,status='fold',edge=[a,b])
    total=sum(map(abs,move.values()))
    peak=max(map(abs,move.values()))
    must(total<=16*U and peak*5<=3*U)
    floor=(math.sqrt(upper/weight)-math.sqrt((upper-gain)/weight))/U
    return dict(**proof,status='candidate',sites=len(move),
                changes=[[x,y,v]for (x,y),v in move.items()],
                guaranteed_mm=floor,total_mm=total/U,peak_mm=peak/U)


def plan(points,limits):
    if limits is None:
        return dict(status='no_model')
    baseline=s.solve(points,limits)
    if baseline['status']!='unresolved':
        return dict(**baseline,route='direct')
    base=[s.raw(*(points[p]for p in t))for t in s.TRI]
    _,(upper,_,weight)=s.gain_bound(points,{},base,limits)
    if upper<=s.MARGIN**2*weight:
        return dict(status='excluded_by_area',rms_bound_mm=math.sqrt(upper/weight)/U,first=baseline)
    move={}
    for k in IN:
        a,b=limits[k]
        h=points[k][2]
        delta=max(a-h,min(0,b-h))
        if delta:
            cap=3*U//5
            move[k]=max(-cap,min(cap,delta))
    goals={i:s.possible_normals(points,s.TRI[i],limits)for i in s.ACTIVE}
    tried=[]
    for n,d in s.SCALES:
        p=proposal(points,base,limits,move,goals,n,d)
        if p['status']=='candidate':
            return dict(**p,route='held',first=baseline,attempts=tried)
        tried.append(p)
    return dict(status='unresolved',first=baseline,attempts=tried)
