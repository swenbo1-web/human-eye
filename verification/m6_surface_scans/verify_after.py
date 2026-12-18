"""Recompute the information diagnosis. The P original schedule is unchanged."""
from pathlib import Path
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,need,save
import after_stop as after
import verify_limits as vl
import early_verify as ev
from after_stop import inf,ps

ARCHIVE='fd3456ef91df3c8ef619897f1380e314cc12e4a38f211c0cab8f44f036ee39b9'


def inputs():
    data=after.vr.io.unbox(HERE/'after_stop.json.gz',ARCHIVE)
    a,jobs=after.inputs()
    need(data['trial']==after.vp.DIGEST and data['fast']==after.vr.FAST)
    need(set(data['cases'])==set(jobs))
    return a,jobs,data['cases']


def ticked(j,t,raw,answers=None):
    if answers is None:
        answers=after.readings(j,t)
    need(list(answers)==raw['locations'])
    if 'supplement' not in raw:
        return ev.geometric(j,t,answers,raw)
    m=ps.model(j,answers)
    vl.inclusion(m,(t,t),list(answers),'addresses')
    return inf.vm.dual(raw,m.jobs,list(answers),(t,t),None)


def verify():
    a,jobs,rows=inputs()
    results={}
    table=Counter()
    for k,(j,t,phase) in jobs.items():
        need(phase==rows[k]['phase'])
        post=rows[k]['tests']
        verdict={}
        for name in after.CODES:
            note=post[name]
            if name=='addresses':
                verify1=ticked(j,t,note)
            elif name=='complete':
                verify1=inf.vm.oracle((t,t),note['row'])
            else:
                ids,m=inf.ranges((j,j),(t,t),name)
                need(note['locations']==ids)
                vl.inclusion(m,(t,t),ids,name)
                verify1=vl.proof(m,note['row'],(t,t))
            need(note['status']==verify1['status'] and 'failure'!=note['status'])
            verdict[name]=verify1
            if note['status']=='constructed':
                break
        need(set(verdict)==set(post))
        table[phase+'_'+(name if verify1['status']=='constructed'else verify1['status'])]+=1
        results[k]=dict(tag=phase,tests=verdict)
    return dict(archive=ARCHIVE,summary=table,cases=results)


if __name__=='__main__':
    ensure_isolated()
    result=verify()
    print(result['summary'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),result))
