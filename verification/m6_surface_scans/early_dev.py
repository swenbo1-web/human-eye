"""Exploratory ordering comparison on known archived readings. No new acquisitions."""
from pathlib import Path
from collections import Counter
import sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,read,loaded,pin,need,sources_lock,verify_sources,ensure_isolated
import pivot_scan as ps
import early


def launch(root,dep,label):
    need(label.startswith('early_')and Path(label).name==label)
    dst=root/'museum'/label
    dst.mkdir()
    a,b,cases=ps.vi.inputs()
    check=pin(root/'INTENT_RECHECK.json')
    need(check['sha256']==ps.MARK)
    summary=loaded(check)['cases']
    order=[(k,s)for k in a['ordered'] for s in (0,1)if
              summary[k]['complete'][s]['status']=='constructed'and
              summary[k]['prior'][s]['status']!='constructed']
    need(len(order)==36)
    origin=read(root/'museum/response_museum/LOCK.json')['registration']
    registry=loaded(origin)
    ic=ps.ic
    ic.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    ic.rt.cones.runtime(dep)
    stamp=save(dst/'LOCK.json',dict(methods=sources_lock(list(HERE.glob('*.py'))),stamp_ns=time.time_ns(),
          developer='after_reveal',order=order,prior=check))
    data={}
    count=Counter()
    for k,s in order:
        jobs,truth,near,reading=ic.setup(a,b,k)
        view=ic.inf.view(root,registry,k)
        j=jobs[s]
        seen={}
        name=k+'_'+str(s)
        result={}
        for arm in ('C','H'):
            sequence=[]
            answers={}
            status=0
            while len(answers)<4:
                receipt=early.decision(j,near,answers,arm)
                fresh=receipt['additional']
                answers.update((i,int(round(reading[s].target[i,2]*ps.period)))for i in fresh)
                group=tuple(sorted(answers))
                if group not in seen:
                    try:
                        seen[group]=save(dst/(name+'_'+str(len(seen))+'.json'),
                            ps.test(j,dict(sorted(answers.items())),view))
                    except Exception:
                        seen[group]=save(dst/(name+'_'+str(len(seen))+'.json'),
                            dict(status='failure',trace=traceback.format_exc()))
                raw=loaded(seen[group])
                count[arm,len(answers),raw['status']]+=1
                sequence.append(dict(request=receipt,evidence=seen[group],answers=sorted(answers.items())))
                if raw['status']=='constructed':
                    status=len(answers)
                    break
            if not status and summary[k]['center'][s]['status']=='constructed':
                status=16
            result[arm]=dict(first=status,stages=sequence)
        data[name]=save(dst/(name+'.json'),result)
        print(name,result['C']['first'],result['H']['first'],flush=True)
    verify_sources(loaded(stamp)['methods'])
    print(save(dst/'RESULTS.json',dict(lock=stamp,records=data,totals={str(q):v for q,v in count.items()})))
    print(count)


if __name__=='__main__':
    ensure_isolated()
    launch(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
