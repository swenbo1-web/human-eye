"""Audit posterior address changes. Recompute placement bounds with exact factors."""
from pathlib import Path
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import reroute_last as rl
from reroute_last import rf
from reroute_finish import va,cc,pv,fm,rx

TRIAL='b2dd7755569079df56f90871cf46f34d88b90ca99681ecc81424e91c4c5f5b7c'


def check(j,t,raw):
    loc=raw['locations']
    reads=va.after.readings(j,t)
    need(set(loc)<=set(reads)and len(loc)==len(set(loc))<=16)
    result=va.ticked(j,t,raw,{i:reads[i]for i in loc})
    need(result['status']==raw['status']and raw['status']in ('constructed','excluded'))
    return result


def verify():
    a,jobs,rows,extra=rl.inputs()
    q=va.after.vr.io.unbox(HERE/'reroute_last.json.gz',TRIAL)
    final=q['trial']
    need(final['case']==rl.CASE and set(extra)=={rl.CASE,'P230v-split'})
    res={}
    table=Counter()
    for k,r in rows.items():
        j,t,tag=jobs[k]
        need(tag==r['origin'])
        gains=[]
        rec=dict(origin=tag,lower=0,checks=[])
        for n,d in enumerate([r]+extra.get(k,{}).get('trials',[])):
            cost=(cc.Price if n==0 else rx.Costs)((j,j),(t,t))
            spec=d['plan']
            budget=(cost.terms if n==0 else cost.proof)(spec['prices'])
            exact=fm.minimum(budget,cost.out)
            need(exact==d['lower'])
            rec['lower']=max(rec['lower'],exact['minimum'])
            loc=d['test']['locations']
            need(loc==pv.ordering(spec,cost)[:16]and len(loc)==16)
            reports=[d['test']]
            if 'examined'in d:
                need(d['binary']['indices']==d['examined']['locations'])
                reports.append(d['examined'])
            if k==rl.CASE and n==2:
                need(loc==final['pre']and final['scored']==16*(len(va.after.readings(j,t))-16))
                _,i,v=final['ranked'][0]
                need(i in loc and v not in loc and len(final['ranked'])==70)
                need(sorted((set(loc)-{i})|{v})==final['test']['locations'])
                reports.append(final['test'])
            for trial in reports:
                tested=check(j,t,trial)
                rec['checks'].append(dict(outcome=tested,addresses=trial['locations']))
                if tested['status']=='constructed':
                    gains.append(tested['minimum_mm'])
        if gains:
            need(rec['lower']<=16 and min(gains)>.021)
            rec.update(status='constructed',best=max(gains))
        else:
            need(rec['lower']>16)
            rec['status']='over_budget'
        table[tag+'_'+rec['status']]+=1
        res[k]=rec
    need(len(res)==11)
    return dict(sources=[rf.ARCHIVE,rl.FINAL,TRIAL],summary=table,cases=res)


if __name__=='__main__':
    ensure_isolated()
    result=verify()
    print(result['summary'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),result))
