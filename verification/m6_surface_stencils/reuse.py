"""Evidence reuse on the already scored independent mesh.

Never replan here. In particular, neither of the two misses changes the
frozen score. A previously tested action must be rechecked before reuse.
"""
from pathlib import Path
from collections import Counter
import sys,hashlib,gzip,json
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import challenge_score as sc
import judge as j,check_signed as signed,crosscheck as g
from crosscheck import demand

LOCK='ca182606c7cce7fa81c5423784677289b690dacf75ea814dcb9d1e84aae6d4ff'
SEAL='d0de6f2b410505062cf3b2a8fd78410abcf3d882d91365e2002d50123cc63066'
SCORE='e8c202467fc27ce2ca3d1d0d33be1ebc20c7c96afc5d1f38ffef570e4ab8c5fb'


def read(root,dense):
    d=root/'challenge_001'
    frozen=j.load(d/'INDEPENDENT.json',SCORE)
    cfg,rec,stamp,reg,keys,pool,mesh=sc.source(root,LOCK,d,SEAL,dense)
    arms={k:sc.wire(d,k,pin,rec['inputs'],keys)for k,pin in rec['runs'].items()}
    return frozen,keys,pool,mesh,arms


def reuse(draft,trial,box,z):
    demand(trial['status']=='candidate')
    end=draft.copy()
    for x,y,delta in trial['changes']:
        a,b,h=draft[x,y]
        end[x,y]=(a,b,h+delta)
    initial=[g.normal(f,draft)for f in g.facets]
    proof=g.credit(draft,end,z,box,initial,False)
    return signed.verify(z,draft,box,dict(trial,guaranteed_mm=proof[0]))


def describe(root):
    table,keys,pool,_,arms=read(root,False)
    transitions=Counter()
    old=0
    equivalents=0
    actions=0
    passes={}
    for k,record in table['records'].items():
        results=record['arms']
        a=results['adjusted']['accepted']
        b=results['no_guard']['accepted']
        c=results['previous']['accepted']
        match=arms['adjusted'][k]
        live=match['decision']['plan']
        if c:
            old+=1
            demand(a and live['changes']==arms['previous'][k]['decision']['plan']['changes'])
        if a:
            actions+=1
            demand(results['signed_only']['accepted']and
                   live['changes']==arms['signed_only'][k]['decision']['plan']['changes'])
            equivalents+=1
        transitions[int(b),int(a)]+=1
        if not b:
            continue
        existing=arms['no_guard'][k]
        before=dict(zip(j.ALL,existing['survey']['limits']))
        after=dict(zip(j.ALL,match['survey']['limits']))
        z=j.raw(pool[record['source']])
        def wider(scope):
            return sum(after[t][0]<before[t][0]or after[t][1]>before[t][1]for t in scope)
        demand(not wider(j.INNER))
        report=reuse(match['points'],existing['decision']['plan'],after,z)
        passes[k]=dict(kind=record['kind'],prior_still_found=a,
                       outside_wider=wider(j.RIM),receipt=report)
    return dict(previous=old,unchanged_among_previous=old,adjusted=actions,
                identical_to_signed=equivalents,old_actions_in_new_box=passes,
                availability=[list(p)+[n]for p,n in sorted(transitions.items())])


if __name__=='__main__':
    root=Path(sys.argv[1])
    report=describe(root)
    print(report['availability'])
    print([k for k,r in report['old_actions_in_new_box'].items()if not r['prior_still_found']])
    file=root/'REUSE.json'
    if '--create'in sys.argv:
        print(j.save(file,report))
    else:
        demand(report==j.load(file))
