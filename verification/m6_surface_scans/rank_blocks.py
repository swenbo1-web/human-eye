"""After the first coordinate bound: allow disjoint, signed groups too.

One basis vector maps a scalar to a pattern of +1 or -1 on a disjoint
subset of unknown vertices. This map is an infinity-norm isometry.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need
import proof_io as io
from slope_rank import inequalities,contract,TICK
import rank_run

INITIAL='e107484ad945af27be568e162fc037e6a50cfc33e671b1226c1791c390287d54'


def restrict(rules,groups):
    inside={}
    for k,g in enumerate(groups):
        need(g and all(type(i)is type(c)is int and i not in inside and abs(c)==1 for i,c in g))
        for i,c in g:
            need(i not in inside)
            inside[i]=(k,c)
    result=[]
    for row,b in rules:
        r={}
        for i,a in row.items():
            if i in inside:
                m,s=inside[i]
                r[m]=r.get(m,0)+s*a
        result.append((r,b))
    return result


def extend(rules,baseline):
    groups=[[(i,1)]for i in baseline['ids']]
    used=set(baseline['ids'])
    order=[]
    for row,b in rules:
        candidates=tuple((i,1 if v>0 else -1)for i,v in sorted(row.items()) if i not in used and v)
        scale=sum(abs(row[i])for i,c in candidates)
        if scale>b:
            order.append((b/scale,candidates))
    for _,g in sorted(order):
        more=[(i,c) for i,c in g if i not in used]
        if not more:
            continue
        test=groups+[more]
        space=restrict(rules,test)
        upper=contract(space,range(len(test)),24)
        if max(upper.values())<TICK:
            groups.append(more)
            used.update(i for i,c in more)
    return groups


def compute():
    previous=io.unbox(HERE/'ranks.json.gz',INITIAL)['cases']
    result={}
    for k,l,jobs,key in rank_run.tasks():
        first=previous[k][l]
        a,b=inequalities(jobs,key)
        note={}
        for name,rows in [('left',a),('right',b),('same',a+b)]:
            note[name]=extend(rows,first[name])
        result.setdefault(k,{})[l]=note
    return result
