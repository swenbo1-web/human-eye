"""Solver-free replay of the development losses, gains and stop times."""
from pathlib import Path
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import proof_io as io
import verify_intent as vi
import early_verify as ev

DIGEST='334027197f9ed87c4fecdd7a44724d8ecaecfcbda352e007cfe44ccdd821a62a'


def inspect():
    d=io.unbox(HERE/'early.json.gz',DIGEST)
    a,b,t=vi.inputs()
    need(d['source']==vi.DIGEST)
    out={}
    for name,notes in d['cases'].items():
        k,x=name.split('_')
        side=int(x)
        vals=vi.ic.setup(a,b,k)
        jobs,truth,near,known=vals
        base=vi.check(t[k][side]['center'],vals,side,'center')
        j=jobs[side]
        tar=truth[side]
        need(t[k][side]['complete']['status']=='constructed'and t[k][side]['prior']['status']!='constructed')
        rolling={'center':base}
        for arm in ('prune_001','prune_002'):
            raw=notes[arm]
            ids=raw['plan']['ids']
            need(len(ids)==len(set(ids))==16 and set(ids)<=set(vi.ic.inf.choices(jobs)))
            hit=vi.ic.inf.read_at((j,j),(tar,tar),ids)
            state=vi.ic.vm.dual(raw['arm'],hit,ids,(tar,tar),None)
            rolling[arm]=dict(state,chosen=raw['plan'].get('chosen'))
        for arm in ('C','H'):
            old={}
            first=0
            duration=0.
            details=[]
            for r in notes[arm]['stages']:
                need(not first)
                step=r['request']
                ids=ev.selection(j,near,arm,old,step)
                duration+=step['seconds']+r['record']['elapsed_s']
                for i in ids:
                    old[i]=int(round(known[side].target[i,2]*2**20))
                need([list(p)for p in sorted(old.items())]==r['answers'])
                check=ev.geometric(j,tar,old,r['record'])
                need(check['status']in ('excluded','constructed'))
                details.append(check)
                if check['status']=='constructed':
                    first=len(old)
            if first:
                need(base['status']=='constructed')
            elif base['status']=='constructed':
                first=16
            need(first==notes[arm]['first'])
            rolling[arm]=dict(first=first,seconds=duration,extra=details)
        out[name]=rolling
    need(len(out)==36)
    scores={}
    for arm in ('center','prune_001','prune_002'):
        scores[arm]=dict(passed=sum(t[arm]['status']=='constructed'for t in out.values()),
            changed=sum(t[arm]['status']!=t['center']['status']for t in out.values()))
    for arm in ('C','H'):
        scores[arm]=dict(initial=Counter(str(t[arm]['first'])for t in out.values()),
           cost=sum((t[arm]['first']or 16)for t in out.values()),
           extra=sum(t[arm]['seconds']for t in out.values()))
    return dict(cases=out,counters=scores,hash=DIGEST)


if __name__=='__main__':
    ensure_isolated()
    d=inspect()
    print(d['counters'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),d))
