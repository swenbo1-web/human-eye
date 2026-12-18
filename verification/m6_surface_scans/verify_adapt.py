"""Out-of-process replay of every conditional receipt under the original prior."""
from fractions import Fraction as F
from pathlib import Path
from collections import Counter,defaultdict
import sys,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import proof_io as io
import verify_responses as vr
import response_trial as rt
import response_score as rs
import reread as runner
import next_read as nr
import response_oracle as ro

ADAPT='1a78d3235270cad77233cb62e0febcd4a769ed1541333a39f7f07a6763cad6d6'


def independent_choice(jobs,prior,offer,quota):
    ids=prior['ticket']['ids']
    new=rt.pending(jobs,prior['values'],prior['ticket'])
    top=offer['prediction']['top']
    rule=offer['rule']
    need(len(top)==len(set(top))==quota and set(top)<=set(nr.available(new,ids)))
    if rule!='conditional':
        need(top==nr.ranks(new,ids)[rule][:quota])
    else:
        steps=offer['prediction']['trace']
        need(not any('abort'in s for s in steps))
        mass=dict(steps[-1]['additional'])
        need(set(mass)<=set(nr.available(new,ids)))
        need(all(-1.e-7<=x<=1.0000001 for x in mass.values())and sum(mass.values())<=quota+1.e-7)
        conditions=[q for x,q in mass.items()if x not in top]
        need(min(mass.get(i,0)for i in top)+1.e-8>=max(conditions,default=0.))
    need(ids+top==offer['measure'])


def inspect():
    jobs,old=rt.baseline()
    base=io.unbox(HERE/'responses.json.gz',ro.HASH)['cases']
    data=io.unbox(HERE/'adapt.json.gz',ADAPT)
    need(data['previous']==ro.HASH)
    first={k:q for k,q in base.items()if rt.gate(q['predicted']['intervals'])=='excluded'}
    n=len(first)
    need(n==13)
    pending={k+'_'+method:q['inputs']for k,q in first.items()for method in runner.ARMS}
    stamp=set()
    tests=defaultdict(list)
    tally={}
    num=0
    for name,quota in [('response_seven',1),('response_nine',2)]:
        group=data['stages'][name]
        need(set(group)==set(pending))
        done={}
        for label,entry in group.items():
            row,method=label.split('_',1)
            prior=pending[label]
            meta=entry['offer']
            need(method==meta['rule'])
            independent_choice(jobs,prior,meta,quota)
            ids=meta['measure']
            val=entry['payload']
            ticket=val['ticket']
            need(ticket['ids']==ids and ticket['binding']==prior['ticket']['binding']and
                 ticket['call']not in stamp and ticket['call']!=prior['ticket']['call'])
            stamp.add(ticket['call'])
            new=rt.pending(jobs,val['values'],ticket)
            truth=first[row]['truth']
            actual=rs.realized(jobs,truth)
            refreshed=dict(truth,call=ticket['call'],ids=ids)
            vr.intact(jobs,actual,new,refreshed,val['values'],ids)
            num+=quota
            result=entry['verdict']
            q=result['geometry']
            status=rt.gate(q)
            need(status==result['status'])
            score=dict(step=name,status=status,ids=ids,query=len(ids),extra=quota,
                  select_s=meta['seconds'],solver_s=result['seconds'])
            m=rt.fr.reading(new,ids,rt.R)
            if status=='unknown':
                # Retain the operational unknown, independent of later diagnostics.
                score.update(initial_upper=q.get('upper',{}).get('upper_mm'))
            else:
                key,report=vr.check_decision(m,ids,q)
                score['audit']=report
                if key is not None:
                    actual_score=rs.effect(actual,key)
                    need(actual_score['passes'])
                    score['gained_mm']=actual_score['minimum_mm']
                    score['moved']=int(np.count_nonzero(io.endpoint(new[0],key)!=new[0].xyz[:,2]))
            if status!='constructed':
                done[label]=val
            tests[label].append(score)
        pending=done
        tally[name]={rule:dict(Counter(v['verdict']['status']for k,v in group.items()
                       if k.endswith('_'+rule)))for rule in runner.ARMS}
    rows={}
    for rule in runner.ARMS:
        seq=[v for k,v in tests.items()if k.endswith('_'+rule)]
        obs=[d for v in seq for d in v]
        rows[rule]=dict(queries=sum(s[-1]['query']for s in seq),first_success=sum(
            s[0]['status']=='constructed'for s in seq),achieved=sum(
            s[-1]['status']=='constructed'for s in seq),
            select_s=math.fsum(z['select_s'] for z in obs),
            solver_s=math.fsum(z['solver_s']for z in obs))
    return dict(paired_extra=num,issued_records=len(stamp),per_step=tally,per_rule=rows,cases=tests)


if __name__=='__main__':
    ensure_isolated()
    d=inspect()
    print(d['per_rule'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),d))
