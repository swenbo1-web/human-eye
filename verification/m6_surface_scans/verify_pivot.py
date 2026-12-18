"""Reconstruct the support cancellation and check every answer, independently of LP status."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter,defaultdict
import sys,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,save,ensure_isolated
import pivot_scan as ps
import verify_limits as vl
import paired_stress
import proof_io as io
import lattice_audit
from lattice import GRID,integer

DIGEST='784f7b551442ef67e568b69da49899b1dad787e3caf352911432cb360936685d'


def inputs():
    a,j,truth,nodes=ps.inputs()
    d=io.unbox(HERE/'pivot.json.gz',DIGEST)
    need(d['prior']==ps.vi.DIGEST)
    return j,truth,nodes,d['cases']


def groups(m):
    comp=paired_stress.combine([m.rows[f][0]for f in m.parallel])
    reps={i:i for i in m.closure()['remaining']}
    for g in comp:
        if set(g)<=set(reps):
            for i in g:
                reps[i]=min(g)
        else:
            for i in g:
                reps.pop(i,None)
    return reps


def stress(m,record):
    before=groups(m)
    terms=defaultdict(int)
    forced=set()
    for f,k,z in record['rows']:
        need(f in m.rows and type(f)is int and type(k)is int and type(z)is int and z>0)
        need(0<=k<len(m.choices))
        for i,v in vl.row(m,k,f).items():
            if i in before:
                terms[before[i]]+=z*v
        forced.add(f)
    # vl.row uses primitive integer columns. Check cancellation in those units.
    need(not any(terms.values())and forced and sorted(forced)==record['forced'])
    need(len(set(before.values()))==record['active'])
    for f in forced:
        m.parallel[f]='tight'
    # Expand consequences by checking slopes for both signs on the isolated corner.
    added=0
    while True:
        pending=[]
        classes=paired_stress.combine([m.rows[f][0]for f in m.parallel])
        leaders={i:min(g)for g in classes for i in g}
        for f,(t,n,quotes)in m.rows.items():
            if f in m.parallel or not set(t)&set(m.initial):
                continue
            labels=[leaders.get(i,i)for i in t]
            if len(set(labels))!=2:
                continue
            i,=[i for i,k in zip(t,labels)if labels.count(k)==1]
            s=[vl.row(m,c,f)[i]for c in range(len(quotes))if vl.dot(n,quotes[c][0])>0]
            if s and min(s)<=0<=max(s):
                pending.append(f)
        if not pending:
            break
        for f in pending:
            m.parallel[f]='propagated'
        added+=len(pending)
    need(added==record['propagated']and len(set(groups(m).values()))==record['remaining'])
    return sorted(forced)


def check(j,request,trial):
    m=ps.model(j,request)
    vl.vb.tie_proofs(m)
    status=trial['status']
    need(status in ('excluded','constructed'))
    if status=='excluded':
        upper=trial['upper']
        force=[stress(m,entry)for entry in upper['stress']]
        bound=ps.cb.dual(m,upper['price'])
        need(bound==upper['upper']and bound['upper_mm']<=.021)
        caps=[]
        clusters=paired_stress.combine([m.rows[f][0]for f in m.parallel])
        tab=upper['sharing']
        need(len(clusters)==len(tab))
        for cluster in clusters:
            actual=tab[str(cluster[0])]
            need(list(cluster)==actual['ids'])
            u=[j.sign*integer(j.xyz[i,2])for i in cluster]
            hi=math.floor(min(m.vertex[i]for i in cluster)*GRID/1000)if set(cluster)<=set(m.initial)else 0
            need(hi==actual['domain_cap'])
            c,_=lattice_audit.scan(u,hi)
            need(c==actual['representable_cap'])
            caps.append(dict(vertices=list(cluster),cap_mm=c*1000/GRID))
        return dict(status=status,maximum_mm=bound['upper_mm'],forced=force,caps=caps)
    row=trial['row']
    y,info=vl.vb.result_key(m,row,False)
    return dict(status=status,key=row['key']['sha256'],nominal=row['nominal'],motion=info)


def inspect():
    j,t,nodes,data=inputs()
    need(len(nodes)==len(set(nodes))==63 and set(ps.SELECT)<=set(nodes))
    full={}
    actual={}
    # All readings are contained in the prior box. An observation shrinks it.
    for i in nodes:
        q=F(float(t.target[i,2]))
        z=round(q*ps.period)
        old=F(float(j.target[i,2]))
        need(abs(q-F(z,ps.period))*1000<=ps.rt.R)
        need(abs(old-F(z,ps.period))*1000+ps.rt.R<=ps.cb.EPS)
        full[i]=z
    initial=check(j,{},data['initial'])
    rest={i:v for i,v in full.items()if i not in ps.SELECT}
    other=check(j,rest,data['other'])
    need(initial['status']==other['status']=='excluded')
    scan={}
    for i in ps.SELECT:
        rows=data[str(i)]
        old=F(float(j.target[i,2]))
        s=round(old*ps.period)
        # Independent integer enumeration in a strict superset of the legal domain.
        width=(ps.cb.EPS-ps.rt.R)*ps.period/1000
        need(width<10)
        grid=[z for z in range(s-11,s+12)if abs(old*ps.period-z)<=width]
        need(set(map(str,grid))==set(rows))
        signs=[round(float(np.float32(float(old)+d*.000006))*ps.period)for d in (-1,1)]
        need(full[i]in signs)
        outcome={str(z):check(j,{i:z},rows[str(z)])for z in grid}
        need(outcome[str(full[i])]['status']=='constructed')
        key=io.key(j.xyz,rows[str(full[i])]['row']['key'])
        detail=io.independent(t,key)
        need(detail['gain']>.021 and not detail['faces_worse']and
           not any(detail[h]for h in ('overshoot','protected_motion','reversal','key_overshoot')))
        actual[str(i)]=dict(detail,tick=full[i])
        scan[str(i)]=dict(minimum=grid[0],maximum=grid[-1],signed=signs,
          excluded=[z for z in grid if outcome[str(z)]['status']=='excluded'],results=outcome)
    # Maximal excluded set and three minimal passing singletons partition all masks.
    failed=1<<len(rest)
    passed=sum(math.comb(len(ps.SELECT),t)*failed for t in range(1,len(ps.SELECT)+1))
    need(passed+failed==1<<len(nodes))
    return dict(digest=DIGEST,initial=initial,other=other,available=len(nodes),actual=actual,
        spectrum=scan,passing_masks=str(passed),excluded_masks=str(failed))


if __name__=='__main__':
    ensure_isolated()
    r=inspect()
    print({k:q['excluded']for k,q in r['spectrum'].items()})
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),r))
