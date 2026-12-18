"""Proof that twenty and one hundred and twenty affected faces need an extra site.

It allows arbitrary sites on or in the faces, with a common boundary and
the original nearest-even placement and inward displacement encoding.
"""
from pathlib import Path
from itertools import combinations
from dataclasses import replace
from fractions import Fraction as F
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import match_plates as mt
from match_plates import nb,vi,rc,it,b,mg,pc
from paths import need,HERE
import density_audit as da
from trajectory import chord_vectors


def domain_check(row):
    j,ans,on=row[2:5]
    tag=mt.digest(j,ans,on)
    spec=mt.registered(tag)
    need(mt.accepts(spec,tag))
    attempts=[None,vars(spec),False]+[replace(spec,**{name:value})for name,value in
        [('chart_sha','f'*64),('representation','binary64'),('representation','image'),
         ('measurement','truncated'),('measurement','unknown'),('unit','mm'),('frame','relative_to_camera'),
         ('interpolation','two_step'),('additional_noise',True),('additional_noise',0),
         ('lineage','projected')]]
    need(not any(mt.accepts(mod,tag)for mod in attempts))
    altered=on.copy()
    altered[0,0]+=1.e-10
    need(not mt.accepts(spec,mt.digest(j,ans,altered)))
    return len(attempts)+1


def independent(q,slot,grid,calibrated,row):
    # Work in rational metres with the adjacent binary32 value on each side.
    j,ans,on,c,r,t=row[2:]
    if slot in ans:
        center=F(ans[slot],2**20)
        delta=F(1,2**21) if calibrated else F(1,2000000)
        need(round(F(float(t[slot,2]))*2**20)==ans[slot])
        need(abs(F(float(j.target[slot,2]))-center)+delta<=F(1,125000))
    else:
        center=F(float(j.target[slot,2]))
        delta=F(1,125000)
    need(center==F(float(c[slot,2])))
    low,high=center-delta,center+delta
    a=F(q.mean[slot]-q.radius[slot],rc.S)
    d=F(q.mean[slot]+q.radius[slot],rc.S)
    need(low<=a<=F(float(t[slot,2]))<=d<=high)
    if grid:
        pa,pb=[np.float32(float(s))for s in (a,d)]
        need(a==F(float(pa))and d==F(float(pb)))
        need(F(float(np.nextafter(pa,np.float32(-np.inf))))<low)
        need(F(float(np.nextafter(pb,np.float32(np.inf))))>high)
    else:
        need(a==low and d==high)


def rows(q,row,policy):
    origin=row[2]
    grid=policy in ('storage','combined')
    instrument=policy in ('instrument','combined')
    for idx in np.unique(origin.patch):
        independent(q,int(idx),grid,instrument,row)
    if policy!='combined':
        return
    for i in range(origin.n,len(q.P)):
        mid=sum(q.mean[v]for v in q.P[i])
        radius=sum(q.radius[v]for v in q.P[i])
        high=(abs(mid)+radius)//4
        need(4*q.mean[i]==mid and high>0)
        step=q.pad[i]
        need(step<<24<=high<step<<25)
        w=np.float32(step/rc.S)
        need(np.spacing(w*2**24)==2*w)


def matching(faces):
    # Enumerate pairs of adjacent triangles. Upper set: even if normal,
    # visibility, fold, protection, dose and all three-dimensional tests are dropped.
    graph={n:set()for n in faces}
    for p,q in combinations(faces,2):
        if len(faces[p]&faces[q])==2:
            graph[p].add(q)
            graph[q].add(p)
    def recurse(todo):
        if not todo:
            yield []
            return
        p=min(todo,key=lambda x:(len(graph[x]&todo),x))
        rest=todo-{p}
        for t in sorted(graph[p]&rest):
            for q in recurse(rest-{t}):
                yield [(min(p,t),max(p,t)),*q]
    return list(recurse(set(faces)))


def witness(R,f,case):
    # Both endpoints are actual binary32 roots inside the original box.
    signs=(1,1,-1)if case.startswith('P221') else (-1,1,1)
    heights={u:R.mean[u]+R.radius[u]*s for u,s in zip(f,signs)}
    v=1318 if case.startswith('P221')else 1003
    if v==1003:
        need(round(F(heights[v],rc.S)*2**20)!=-349)
    near=np.nextafter(np.float32(heights[v]/rc.S),np.float32(-np.inf))
    heights[v]=rc.component(near)
    if v==1003:
        need(round(F(heights[v],rc.S)*2**20)==-349)
    for i,z in heights.items():
        need(z==rc.component(np.float32(z/rc.S)))
        need(abs(z-R.mean[i])<=R.radius[i])
    return heights


def failures(R,p,root,edge):
    qq=b.Board(R)
    side=qq.mid[p].index(edge)
    tri=qq.faces[p]
    i,j,k=tri[side:]+tri[:side]
    # Closest even once from the two real binary32 samples.
    q=(root[i]+root[j])//2
    need(q*2==root[i]+root[j])
    value=np.float32(q/rc.S)
    snap=rc.component(value)
    need(abs(snap-q)<=min(abs(rc.component(np.nextafter(value,np.float32(x)))-q)
                          for x in (-np.inf,np.inf)))
    if not int(value.view('u4'))%2==0:
        need(abs(snap-q)<min(abs(rc.component(np.nextafter(value,np.float32(x)))-q)
                             for x in (-np.inf,np.inf)))
    # Independently check this midpoint's geometry and the farthest
    # allowed inward key. A different numerical convention is out of scope.
    need(np.array_equal(R.base[edge],mg.xyz((R.j.xyz[i]+R.j.xyz[j])*.5)))
    z=R.key[edge]
    start=R.base[edge,2]
    def reaches(key):
        v=mg.evaluate(start,key)
        return max(abs(F(float(key))-F(start)),abs(F(float(v))-F(start)))
    allowance=F(sum(abs(R.x1[h][2]-R.x0[h][2])for h in (i,j)),2*rc.S)
    probe=np.nextafter(z,np.float32(R.j.sign*np.inf))
    need(reaches(z)<=allowance<reaches(probe))
    heights=root|{edge:snap}
    wrong=[]
    for idx,t in enumerate(((i,edge,k),(edge,j,k))):
        now=chord_vectors(R.x0,t)
        later=chord_vectors(R.x1,t)
        goal=chord_vectors([(*R.x0[v][:2],heights[v]) for v in t],(0,1,2))
        if da.cosine(now,later,goal)>0:
            wrong.append(idx)
    return wrong,heights


def price(R,name):
    active=R.considered()
    n=len(active)
    least=(n+1)//2
    if name not in mt.SPECIAL:
        return dict(lower=least)
    the_face=mt.SPECIAL[name]
    board=b.Board(R)
    face=board.faces[the_face]
    root=witness(R,face,name)
    bad={}
    sets={}
    for edge in board.mid[the_face]:
        failures_,raw=failures(R,the_face,root,edge)
        if failures_:
            bad[edge]=failures_
            sets[edge]=raw
    if name.startswith('P230'):
        need(n==120 and len(bad)==3)
        perfect=None
    else:
        perfect=matching({i:set(board.faces[i])for i in active})
        need(n==20 and len(perfect)==3 and all((1174,1241)in group for group in perfect))
        need(list(bad)==[2362]and set(R.star[2362])=={1174,1241})
        alternative=root.copy()
        alternative[1318]=R.mean[1318]+R.radius[1318]
        need(not failures(R,the_face,alternative,2362)[0])
    return dict(lower=least+1,site=the_face,failed={str(k):v for k,v in bad.items()},
                roots={str(i):z for i,z in root.items()},matchings=perfect)
