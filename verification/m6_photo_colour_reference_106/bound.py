"""Retrospective lower bounds on texture gradient error at the 105 colour target.

Only for independent scoring. No rendering, candidate construction or write access.
"""
from collections import Counter, deque
from itertools import product
from pathlib import Path
import hashlib
import json
import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
read=lambda p:json.loads(p.read_bytes())


def checked(stamp):
    p=Path(stamp["path"])
    assert hashlib.sha256(p.read_bytes()).hexdigest()==stamp["sha256"]
    return p


def minimum_cut(n,arcs):
    # n and n+1 are source and sink. Check the final cut against the flow.
    s,t=n,n+1
    graph=[{} for _ in range(n+2)]
    for u,v,w in arcs:
        graph[u][v]=graph[u].get(v,0)+w
        graph[v].setdefault(u,0)
    flow=0
    while True:
        q=deque([s])
        prev={s:s}
        while q and t not in prev:
            i=q.popleft()
            for j,capacity in graph[i].items():
                if capacity and j not in prev:
                    q.append(j)
                    prev[j]=i
        if t not in prev:
            assert sum(w for u,v,w in arcs if u in prev and v not in prev)==flow
            return flow
        delta=1<<60
        j=t
        path=[]
        while j!=s:
            i=prev[j]
            delta=min(delta,graph[i][j])
            path.append((i,j))
            j=i
        for i,j in path:
            graph[i][j]-=delta
            graph[j][i]+=delta
        flow+=delta


def layer(on,mutable,p,q):
    # Binary residual superlevel. Fixed zeros include the undamaged exterior.
    # Scale edge costs by q and charge p for each residual unit retained.
    free={x:i for i,x in enumerate(sorted(on & mutable))}
    base=0
    arcs=[]
    s,t=len(free),len(free)+1
    for x,y in on:
        node=free.get((x,y),s)
        if node==s:
            base+=p
        else:
            arcs.append((node,t,p))
        for other in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
            target=t if other not in on else free.get(other,s)
            if node==target:
                continue
            if node==s and target==t:
                base+=q
            elif node!=t and target!=s:
                arcs.append((node,target,q))
    return base+minimum_cut(len(free),arcs)


def bound(error,support):
    # Every channel in all three inputs has a single sign or is zero.
    # Absolute value cannot increase TV. Within this relaxation, stack integer
    # superlevels. Dropping nesting can only lower a minimum.
    assert all(not (col.min()<0<col.max()) for col in np.array(list(error.values())).T)
    levels=Counter()
    for k in range(3):
        for t in range(1,1+max(abs(e[k]) for e in error.values())):
            levels[frozenset(x for x,e in error.items() if abs(e[k])>=t)]+=1
    rgb=sum(len(lev)*m for lev,m in levels.items())
    tv=sum(layer(lev,set(),0,1)*m for lev,m in levels.items())
    assert rgb==sum(abs(v) for e in error.values() for v in e)
    assert tv==sum(sum(abs(v-u) for v,u in zip(error.get((x,y),(0,)*3),error.get((x+dx,y+dy),(0,)*3)))
                   for x in range(min(x for x,y in error)-1,max(x for x,y in error)+1)
                   for y in range(min(y for x,y in error)-1,max(y for x,y in error)+1)
                   for dx,dy in [(1,0),(0,1)])
    rows=[]
    for p,q in [(0,1),(1,16),(1,8),(1,4),(3,8),(1,2),(5,8),(3,4),(1,1),(3,2),(2,1),(3,1),(4,1)]:
        cost=sum(layer(lev,support,p,q)*m for lev,m in levels.items())
        assert cost<=p*rgb+q*tv
        lower=(cost-p*(rgb*9//10)+q-1)//q
        rows.append(dict(p=p,q=q,minimum_relaxed_cost=cost,gradient_lower_bound=lower))
    best=max(rows,key=lambda x:x["gradient_lower_bound"])
    return dict(rgb_before=rgb,gradient_before=tv,mutable=len(support),
                required_error_at_most=rgb*9//10,strongest=best,
                proves_incompatibility=best["gradient_lower_bound"]>tv)


def self_test():
    region={(0,0),(1,0),(2,0),(1,1),(2,1)}
    for flags in product([0,1],repeat=len(region)):
        free={x for x,v in zip(sorted(region),flags) if v}
        for p,q in [(1,4),(0,1),(2,1)]:
            scores=[]
            for bits in product([0,1],repeat=len(free)):
                active=(region-free)|{x for x,v in zip(sorted(free),bits) if v}
                edges=sum(4-2*(((x+1,y) in active)+((x,y+1) in active)) for x,y in active)
                scores.append(len(active)*p+edges*q)
            assert layer(region,free,p,q)==min(scores)


def main():
    self_test()
    score=read(ROOT/"vault/SCORE.json")
    result={}
    for key,inputs in score.items():
        clean,current=[np.asarray(Image.open(checked(inputs[k])))[:,:,:3] for k in ("clean","current")]
        yx=np.argwhere((clean!=current).any(2))
        assert set(map(tuple,yx))==set(map(tuple,np.load(checked(inputs["indices"]))["yx"]))
        assert yx.min()>1 and (yx.max(0)+2<clean.shape[:2]).all()
        errors={(int(x),int(y)):tuple(map(int,current[y,x].astype(int)-clean[y,x])) for y,x in yx}
        pin=read(ROOT/("TEST_LOCK.json" if key=="holdout" else "B_LOCK.json"))["outputs"][key]
        last=pin.get("final",pin)
        final=set(map(tuple,last["proposed"]))
        first=final|set(map(tuple,last["exclusion"]))
        if "first" in pin:
            assert first==set(map(tuple,pin["first"]["proposed"]))
        assert first<=errors.keys()
        result[key]={name:bound(errors,allowed) for name,allowed in
                     (("before_exclusion",first),("after_exclusion",final),("oracle_mask",set(errors)))}
        print(key,[(name,row["mutable"],row["gradient_before"],row["strongest"]["gradient_lower_bound"]) for name,row in result[key].items()])
    (HERE/"BOUND.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    main()
