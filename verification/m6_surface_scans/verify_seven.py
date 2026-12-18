"""Independent replay of the seventh paired observation at all eligible sites."""
from pathlib import Path
from collections import Counter,defaultdict
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated
import proof_io as io
import seventh
import verify_responses as review
import verify_adapt
import response_trial as rt
import response_oracle as ro
import response_score as rs
import next_read as nr
import height_proof as hp

SEVEN='d44a4e282c98c413bd9e2cd553818d6065f24dcfe6dcbc2e6648c17b152ec8b4'


def verify():
    start=time.perf_counter()
    raw=io.unbox(HERE/'seven.json.gz',SEVEN)
    source=io.unbox(HERE/'responses.json.gz',ro.HASH)['cases']
    arms=io.unbox(HERE/'adapt.json.gz',verify_adapt.ADAPT)['stages']['response_seven']
    jobs,_=rt.baseline()
    options=nr.available(jobs,rt.IDS)
    need(raw['previous']==ro.HASH and len(options)==52)
    permitted={k for k,v in source.items()if rt.gate(v['predicted']['intervals'])=='excluded'}
    need(set(raw['cases'])==permitted and len(permitted)==13)
    catalog={}
    best=defaultdict(list)
    checked=observed=0
    for k,answers in raw['cases'].items():
        need(set(answers)==set(map(str,options)))
        truth=rs.realized(jobs,source[k]['truth'])
        matches=Counter()
        success=[]
        remaining=[]
        exclusions=[]
        for j in options:
            d=answers[str(j)]
            ids=rt.IDS+[j]
            need(j==d['additional']and d['case']==k)
            obs=d['ticks']
            # Rebuild every tick from the binary32 cold readings, rounded as integers.
            for a,t in zip(truth,obs,strict=True):
                exact=a.target[ids,2]*2.**20
                need(np.array_equal(np.rint(exact),t))
            new=seventh.supply(jobs,ids,obs)
            m=rt.fr.reading(new,ids,rt.R)
            raw_note=d['result']
            note=raw_note['original']
            state=raw_note['status']
            if state=='unknown':
                remaining.append(j)
            elif 'supplement'in raw_note:
                y,proof=hp.check(m,note,rt.R,raw_note['supplement'])
                need(state=='constructed')
            else:
                y,bound=review.check_decision(m,ids,note)
                need(state==bound['status'])
                if y is None:
                    exclusions.append(bound['upper_mm'])
            if state=='constructed':
                success.append(j)
                best[j].append(k)
                effect=rs.effect(truth,y)
                need(effect['passes'])
            checked+=1
            for arm in ('nearest','largest','conditional'):
                prev=arms[k+'_'+arm]
                if prev['offer']['measure']==ids:
                    same=prev['payload']['values']
                    need([i['values']for i in same['answers']]==obs)
                    observed+=1
                    before=prev['verdict']['status']
                    need(before==state or (k=='U02'and arm=='largest'and before=='unknown'and state=='constructed'))
                    if state=='constructed':
                        need(prev['verdict']['geometry']['key']==note['key'])
                        matches[arm]+=1
        catalog[k]=dict(useful=success,unresolved=remaining,excluded=len(exclusions),
             largest_exclusion=max(exclusions,default=None),methods=dict(matches))
        print(k,len(success),len(remaining),round(time.perf_counter()-start,1),flush=True)
    need(observed==39 and checked==676)
    hit={arm:sum(q['methods'].get(arm,0)for q in catalog.values())
        for arm in ('nearest','largest','conditional')}
    high=max(map(len,best.values()))
    return dict(cases=catalog,total=checked,compared_cold=observed,
        realized=sum(len(q['useful'])for q in catalog.values()),
        unknown=sum(len(q['unresolved'])for q in catalog.values()),
        hit_any=sum(bool(q['useful'])for q in catalog.values()),
        fixed_max=high,at_fixed_max=sorted(i for i,t in best.items()if len(t)==high),
        methods_posthoc=hit)


if __name__=='__main__':
    ensure_isolated()
    state=verify()
    print({k:v for k,v in state.items()if k!='cases'})
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),state))
