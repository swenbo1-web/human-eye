"""Exact vertex questions required by a frozen step's tilt and depth constraints."""
from fractions import Fraction as F
from functools import lru_cache
from itertools import product,combinations
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need
from mixture import CORNERS,normal_ok
from trajectory import chord_vectors
import proof_io as io
import certified_band as cb
import surface_error as se
import verify_band as vb
import band_finish as bf
import trace_check


def plans():
    first=trace_check.source()
    width=bf.data()
    last=io.unbox(HERE/'finish.json.gz',vb.FINISH)['cases']
    result={}
    for k,b in width.items():
        h=b['high']
        test=first[k]['center']if h==0 else b['queries'][str(h)]
        if k in last and last[k]['status']=='constructed':
            test=last[k]
        need(test['status']=='constructed')
        old=first[k]['original']['attempts'][-1]
        result[k]={'N':(None,old['index']),'R':(test['key'],test['index'])}
    return result


def minimal(items):
    # Empty hyperedges would assert failure on the nominal values.
    todo=set(tuple(sorted(item))for item in items)
    need(()not in todo)
    return tuple(sorted((s for s in todo if not any(t in todo
          for k in range(1,len(s)) for t in combinations(s,k))),key=lambda e:(len(e),e)))


def local(jobs,key):
    m=se.Tube(jobs,cb.EPS,'independent')
    need(m.bits==CORNERS and CORNERS==list(product((0,1),repeat=3)))
    j=jobs[0]
    _,end=m.moved(key)
    cur=j.xyz[:,2]
    groups={}
    for p,z in enumerate((key,io.endpoint(j,key))):
        for i in np.flatnonzero(z!=cur).tolist():
            for h,t in enumerate(m.jobs):
                gap=F(j.sign*1000)*(F(float(t.target[i,2]))-F(float(z[i])))
                need(gap>=0)
                if gap<cb.EPS:
                    groups.setdefault((i,),['limit',p,h])
    for f,(tri,n,both)in m.rows.items():
        e=chord_vectors(end,tri)
        if all(v*n[2]==w*e[2]for v,w in zip(e,n)):
            continue
        for arm in (0,1):
            t=[a for a,z in both[8*arm:8*arm+8]]
            center=[v+w for v,w in zip(t[0],t[7])]
            need(normal_ok(n,e,center))
            if all(normal_ok(n,e,a)for a in t):
                continue
            # Twice each nominal normal plus the exact pulsed columns.
            columns=[tuple(q-r for q,r in zip(t[k],t[0]))for k in [4,2,1]]
            for mask in range(1,8):
                ids=[u for u in range(3)if mask>>u&1]
                cut=tuple(sorted(tri[i] for i in ids))
                if any(x in groups for k in range(1,len(cut)+1)for x in combinations(cut,k)):
                    continue
                for signs in product((-1,1),repeat=len(ids)):
                    candidate=tuple(v+sum(d*columns[i][axis]for i,d in zip(ids,signs))
                                      for axis,v in enumerate(center))
                    if not normal_ok(n,e,candidate):
                        groups[cut]=['angle',f,arm,[signs[ids.index(i)] if i in ids else 0 for i in range(3)]]
                        break
    return [(s,groups[s])for s in minimal(groups)]


def connected(edges):
    leader={}
    groups={}
    for row in edges:
        root=min(leader.get(i,i)for i in row)
        current=groups.setdefault(root,set())
        for i in row:
            label=leader.get(i)
            if label is not None and label!=root:
                block=groups.pop(label)
                current.update(block)
                for j in block:
                    leader[j]=root
            current.add(i)
            leader[i]=root
    result={k:[]for k in groups}
    for row in edges:
        result[leader[row[0]]].append(row)
    return [tuple(v)for v in result.values()]


def optimal(edges):
    """Branch on one vertex. Ties use lexicographically least sorted set."""
    def union(comps):
        return tuple(sorted({i for part in comps for i in part}))
    @lru_cache(None)
    def opt(c):
        if not c:
            return ()
        forced={s[0]for s in c if len(s)==1}
        if forced:
            return union([forced,opt(tuple(s for s in c if forced.isdisjoint(s)))])
        blocks=connected(c)
        if len(blocks)>1:
            return union(opt(b)for b in blocks)
        degrees={}
        for s in c:
            for i in s:
                degrees[i]=degrees.get(i,0)+6//len(s)
        pivot=min(degrees,key=lambda i:(-degrees[i],i))
        take=union([(pivot,),opt(tuple(s for s in c if pivot not in s))])
        leave=opt(minimal(tuple(i for i in s if i!=pivot)for s in c))
        return min([take,leave],key=lambda v:(len(v),v))
    solution=opt(minimal(edges))
    count=opt.cache_info().misses
    opt.cache_clear()
    return list(solution),count
