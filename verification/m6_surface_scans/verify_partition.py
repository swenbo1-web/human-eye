"""Last five per-code exclusions and 12 one-bit option families.

Use with 'codes', 'twilight', 'exchange' for the full argument. Claimed
option families are conditional on the retained 15 readings, the specified
new address, nominal chart, uncertainty, permission mask, and loss model.
"""
from pathlib import Path
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,ensure_isolated,save
import verify_exchange as ve
import edge_cover as cover
import answers_bit as bit

PT='1a7cdc604f1bc8a831d73a1c7b5d450d1c1feaea301618dba096a287856c1e82'
GROUP='fd2d61ab2dc445aff582861d2035e349c39fd5e548c56d53972e5e7d92401054'
ls=ve.ls
io=ve.io


def verify():
    then=time.perf_counter()
    j,a,_,_,cells=bit.ui.br.inputs()
    extras=ve.evidence()
    table=io.unbox(HERE/'partition.json.gz',PT)
    cases={}
    job,prior,batches=ve.sp.remaining()
    need(a==prior)
    for k,tree in table['trees'].items():
        b=batches[int(k)]
        i,v,x=ve.id3(b)
        need(extras[i,v,x]['status']=='open')
        s=ve.ep.switch(a,b)
        bound=cover.audit(j,s,tree)
        need(bound['upper_pm']<=21_000_000_000 and bound['tests']>0)
        cases[f'{i}_{v}_{x}']=bound
    need(set(cases)=={'_'.join(map(str,k))for k,r in extras.items()if r['status']=='open'})
    doc=io.unbox(HERE/'shares.json.gz',GROUP)
    need(len(cases)==5 and len(doc['proposals'])==12)
    checks={ve.id3(r):r for r in doc['tests']}
    need(len(checks)==len(doc['tests'])==8)
    controls={}
    for item in doc['proposals']:
        i,v=item['i'],item['v']
        need(i in cells and v in a and (i,v)not in controls)
        controls[i,v]=item
    budgets=Counter()
    counts=Counter()
    result=[]
    audit={}
    for v in sorted(a):
        m={k:t for k,t in a.items()if k!=v}
        for i in sorted(cells):
            yes=[]
            got=controls.get((i,v))
            ticks=ve.ev.checked(j,m,i)
            need(ticks==[code for code,_,_ in cells[i]])
            for x in ticks:
                row=extras.get((i,v,x))
                passes=row is not None and row['status']in ('constructed','twilight')
                if got is None:
                    need(not passes)
                else:
                    d,c=got['condition']
                    need(d in (-1,1)and c in ticks)
                    need(passes==((x-c)*d>=0))
                budgets['cells']+=1
                if not passes:
                    continue
                s=m|{i:x}
                key=got['key']
                if row['trial']['key']!=key:
                    record=checks.pop((i,v,x))
                    need(record['result']['key']==key)
                    score=ve.supplement(j,ls.pc.ps.model(j,s).jobs[0],s,record)
                    audit[f'{i}_{v}_{x}']=score['cover']
                yes.append(x)
                counts[i]+=1
            if yes:
                budgets['active']+=1
                need(0<len(yes)<len(ticks))
                result.append(dict(omitted=v,queried=i,passes=yes,total=len(ticks),
                             rule=got['condition'],key=got['key']['sha256']))
            else:
                budgets['inactive']+=1
    need(not checks and len(result)==12 and sum(counts.values())==40)
    need(budgets==dict(active=12,inactive=788,cells=12608))
    return dict(complete=cases,controls=result,extra_checks=audit,passed=dict(counts),
             excluded=budgets['cells']-sum(counts.values()),seconds=time.perf_counter()-then,
             families=dict(budgets),dependencies=['codes','exchange','twilight'])


if __name__=='__main__':
    ensure_isolated()
    out=verify()
    print(out['families'],out['passed'],out['excluded'],out['complete'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),out))
