"""Recheck already-opened cold mask results and exact lower bounds. No optimization package."""
from pathlib import Path
from collections import Counter
from itertools import product
import sys,time,math,random
sys.path.insert(0,str(Path(__file__).resolve().parent))
import conditional_cost as cc
import posterior_run as pr
import factor_min as fm
import proof_io as io
from paths import need,HERE,save,ensure_isolated

vm=pr.vm
POSTERIOR='a7181af1c313ed86ced5f162d8c51cc95fef241a57eb783e66f4615a582a80df'


def inputs():
    q=io.unbox(HERE/'posterior.json.gz',POSTERIOR)
    need(q['prior']==pr.CHECK and q['schema']==1 and q['units']=='metres')
    a,b=vm.inputs()
    order=[k for k in a['ordered']if k in q['cases']]
    need(set(q['cases'])==set(order)and len(order)==9)
    return a,b,order,q['cases']


def check_trial(test,jobs,truth):
    nodes=test['ids']
    need(len(set(nodes))==len(nodes) and set(nodes)<=set(pr.inf.choices(jobs)))
    center=pr.inf.read_at(jobs,truth,nodes)
    model=pr.rt.fr.reading(center,nodes,pr.rt.R)
    pr.vl.inclusion(model,truth,nodes,'addresses')
    rec=dict(row=test['decision'],status=test['status'],locations=nodes)
    if 'supplement'in test:
        rec['supplement']=test['supplement']
    report=vm.dual(rec,center,nodes,truth,None)
    need(report['status']==test['status'])
    return report


def ordering(plan,cost):
    weights=dict(plan['weights'])
    need(len(weights)==len(plan['weights'])and set(weights)<=set(cost.selectable))
    need(all(0.<w<=1.000001 for w in weights.values()))
    ranked=plan['ranked']
    need(len(set(ranked))==len(ranked)==len(cost.selectable)and set(ranked)==set(cost.selectable))
    w=[weights.get(i,0.)for i in ranked]
    need(all(u>=v-2.e-9 for u,v in zip(w,w[1:])))
    return ranked


def small():
    # Binary elimination independently checked against exhaustive assignments.
    rng=random.Random(427620915)
    trials=0
    for n in range(1,10):
        for r in range(16):
            pool=range(n)
            terms=[]
            for _ in range(2*n):
                size=rng.randint(1,min(3,n))
                terms.append((rng.sample(pool,size),[rng.randint(-10**19,10**19)for b in range(2**size)]))
            table=dict(constant=rng.randint(-100,100),variables=list(pool),factors=terms)
            fixed=rng.sample(pool,rng.randint(0,n))
            seen=set(fixed[::2])
            out=set(fixed)-seen
            variable=set(pool)-seen-out
            best=min(fm.score(table,seen|{i for i,x in zip(variable,s)if x})
                      for s in product(range(2),repeat=len(variable)))
            p=fm.minimum(table,out,seen)
            need(p['integer']==best and seen<=set(p['raw_labels'])<=set(pool)-out)
            trials+=1
    return trials


def audit():
    a,b,order,q=inputs()
    counts=[Counter(),Counter()]
    rows={}
    for k in order:
        jobs,truth=pr.inf.setup(a,b,k)
        pricer=cc.Price(jobs,truth)
        both=[]
        need(len(q[k])==2)
        for i,page in enumerate(q[k]):
            plan=page['plan']
            need((page['level'],page['steps'])==((1,14),(2,13))[i])
            rank=ordering(plan,pricer)
            model=pricer.terms(plan['prices'])
            proof=fm.minimum(model,pricer.out)
            need(proof==page['proof'])
            need(page['test']['ids']==rank[:16])
            r=check_trial(page['test'],jobs,truth)
            counts[i][r['status']]+=1
            if r['status']=='constructed':
                need(proof['minimum']<=16)
            both.append(dict(minimum=proof['minimum'],width=proof['largest'],test=r))
        rows[k]=both
    return dict(cases=rows,counts=counts,random_tables=small(),prior=POSTERIOR)


if __name__=='__main__':
    ensure_isolated()
    z=audit()
    print(z['counts'],z['random_tables'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),z))
