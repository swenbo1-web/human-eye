"""Operator-side selective reacquisition and retention of every raw receipt."""
from pathlib import Path
import sys,time,secrets
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,read,need,save,pin,verify,loaded,ensure_isolated,sources_lock,verify_sources
import lab
import reread
import response_run as owner
import response_trial as rt
import response_oracle as ro
import pack


def invoke(area,root,dep,action,conf):
    args=save(area/(action.upper()+'.json'),conf)
    obs=lab.python(area,action,HERE/'reread.py',root,dep,action,verify(args),args['sha256'])
    if obs['returncode']!=0:
        print(verify(obs['log']).read_text('utf8')[-1600:])
    need(obs['returncode']==0)
    path=pin(area/action/'LOCKED.json')
    need(loaded(path)['request']==args)
    return path,{k:loaded(p)for k,p in loaded(path)['items'].items()}


def stage(root,dep,area,prior,bottom,rules,quota,source):
    area.mkdir()
    old=save(area/'BEFORE.json',prior)
    a,selected=invoke(area,root,dep,'select',dict(data=old,prior=rt.rc.READING,rules=rules,count=quota))
    need(set(selected)==set(prior))
    queries={}
    for k,r in selected.items():
        choices=source[bottom[k]]
        queries[k]=dict(records=choices,ids=r['measure'],call=secrets.token_hex(16))
    requests=save(area/'ACQUIRE.json',queries)
    cold=save(area/'TAKE.json',dict(requests=requests,output='TICKS.json'))
    binary=read(root/'runtime/DEPLOY.json')['blender']
    owner.record(area,'measure',binary,'tick',cold)
    new=owner.issue(loaded(requests),read(area/'TICKS.json'))
    for k,v in new.items():
        previous=prior[k]['values']
        ids=previous['ids']
        need(ids==v['values']['ids'][:-quota]and v['ticket']['call']!=previous['call'])
        for r,t in zip(previous['answers'],v['values']['answers'],strict=True):
            need(r['source']==t['source']and r['values']==t['values'][:-quota])
    given=save(area/'RETURNED.json',new)
    second,result=invoke(area,root,dep,'answer',dict(data=given,prior=rt.rc.READING))
    need(set(result)==set(new))
    summary={k:dict(offer=selected[k],payload=new[k],verdict=result[k])for k in result}
    remaining={k:new[k]for k,v in result.items()if v['status']!='constructed'}
    print(area.name,len(summary),'complete',len(summary)-len(remaining),flush=True)
    ref=save(area/'STAGE.json',dict(placement=a,requested=requests,answers=given,rules=rules,
                         budget=quota,closed=second,remaining=list(remaining)))
    return ref,remaining,summary


def plan(root,dep,folder):
    need(Path(folder).name==folder and folder.startswith('response_more'))
    out=root/folder
    out.mkdir()
    raw=root/'response_002'
    outcomes=pin(raw/'DECISIONS.json')
    need(outcomes['sha256']=='5bd6280ae0c23be0f2b62b27f62c0cf96e038856bdcdde0251f718bb3cb9ef29')
    first=loaded(outcomes)
    src=read(raw/'SOURCES.json')
    payload=loaded(first['delivered'])
    cases=[k for k,f in first['cases'].items()if rt.gate(loaded(f)['intervals'])!='constructed']
    need(len(cases)==13)
    ids={k+'_'+rule:k for k in cases for rule in reread.ARMS}
    rules={k:k.split('_',1)[1]for k in ids}
    methods=sources_lock([HERE/'FOLLOW_UP.md']+list(HERE.glob('*.py')))
    lock=save(out/'LOCK.json',dict(methods=methods,seed=outcomes,cases=ids,
               budgets=[7,9],posthoc=True,rules=rules,start_ns=time.time_ns()))
    prior={k:payload[old]for k,old in ids.items()}
    records={}
    trials={}
    for label,quota in [('response_seven',1),('response_nine',2)]:
        p,prior,offer=stage(root,dep,out/label,prior,ids,{k:rules[k]for k in prior},quota,src)
        records[label]=p
        trials[label]=offer
        verify_sources(methods)
    finish=save(out/'FINISH.json',dict(lock=lock,stages=records,edit_allowed=False))
    pack.export(out/'adapt.json.gz',dict(schema=1,units='metres',source=finish['sha256'],
                previous=ro.HASH,stages=trials))


if __name__=='__main__':
    ensure_isolated()
    plan(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
