"""Separate W worker. One planned list and only its own acquisition history."""
from collections import Counter
from pathlib import Path
import math,sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,save,verify,loaded,pin,read,ensure_isolated,hashed,encoded
import alternate_claim as ac
import prospect_protocol as pc
import prospect_names,cones,intake


def answers(j,k,source,history,near):
    # Same original response protocol. Only the authorized research list differs.
    need(len(source)==64 and near==sorted(set(near))and len(near)==len(pc.window(j)))
    need(set(near)<=set(ac.admissible(j)) and set(near)!=set(pc.window(j)))
    asked=set()
    prior={}
    for level,t in zip((1,4,16),history):
        v=pc.verify_reply(t)
        c=t['context']
        need(c['source']==source and c['case']==k and c['stream']=='H'and c['call']not in asked)
        need(c['previous']==list(prior) and c['step']==min(len(near),level))
        need(type(v)is list and len(v)==len(c['ids'])and c['ids'])
        asked.add(c['call'])
        for i,z in zip(c['ids'],v,strict=True):
            need(type(z)is int and type(i)is int and i in near and i not in prior)
            need(z in pc.ps.alphabet(j,i))
            prior[i]=z
    need(len(history)==len(asked))
    return prior


def work(root,dep,ticket):
    prospect_names.install()
    t0=time.perf_counter()
    path=verify(ticket).parent
    msg=loaded(ticket)
    part=loaded(msg['batch'])
    arm,step=msg['arm'],msg['step']
    need((arm=='_'and step==0)or(arm=='H'and step in pc.early.STAGES))
    data=pc.io.unbox(verify(msg['charts']),msg['charts']['sha256'])
    registry=loaded(msg['registry'])
    need(data['source']==msg['registry']['sha256'] and registry['selected']==data['ordered'])
    planned=loaded(msg['portfolio'])['windows']
    intake.install(read(root/'runtime/DEPLOY.json'))
    cones.runtime(dep)
    reports={}
    counts=Counter()
    for k in data['ordered']:
        if k not in part:
            continue
        item=part[k]
        j=pc.job(data,k)
        near=planned[k]
        prior=answers(j,k,item['source'],[loaded(r)for r in item['history']],near)
        need(len(prior)==min(step,len(near)))
        view=pc.ps.ic.inf.view(root,registry,k)
        then=time.perf_counter()
        try:
            result=pc.assess(j,prior,view)
        except Exception:
            result=dict(status='unresolved_error',trace=traceback.format_exc(),elapsed_s=time.perf_counter()-then)
        status=result['status']
        if status=='constructed':
            next_step=dict(decision='stop_with_witness')
        elif len(prior)==len(near):
            next_step=dict(decision='end_of_envelope')
        else:
            try:
                next_step=dict(decision='ask',plan=pc.early.decision(j,near,prior,'H'))
            except Exception:
                next_step=dict(decision='error_stop',trace=traceback.format_exc())
        counts[status]+=1
        reports[k]=save(path/(k+'.json'),dict(source=item,prior_heights=list(prior.items()),window=near,
               terminal=result,arm=arm,next={'H':next_step},step=step,start_to_result_s=time.perf_counter()-then))
    need(set(part)==set(reports))
    save(path/'OUTCOMES.json',dict(request=ticket,outcomes=reports,counts=counts,elapsed_s=time.perf_counter()-t0))


if __name__=='__main__':
    ensure_isolated()
    stamp=pin(sys.argv[3])
    need(stamp['sha256']==sys.argv[4])
    work(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),stamp)
