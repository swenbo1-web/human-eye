"""Single stream and horizon worker. Inputs do not include true targets or sibling stream."""
from pathlib import Path
from collections import Counter
import sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import read,need,save,pin,verify,loaded,ensure_isolated
import prospect_protocol as pc
import intake,cones


def run(root,dep,request):
    start=time.perf_counter()
    path=verify(request).parent
    msg=loaded(request)
    arm=msg['arm']
    step=msg['step']
    need((arm=='_' and step==0)or(arm in pc.ARMS and step in pc.early.STAGES))
    data=pc.io.unbox(verify(msg['charts']),msg['charts']['sha256'])
    registry=loaded(msg['registry'])
    need(data['source']==msg['registry']['sha256']and data['ordered']==registry['selected'])
    intake.install(read(root/'runtime/DEPLOY.json'))
    cones.runtime(dep)
    tasks=loaded(msg['batch'])
    out={}
    counts=Counter()
    for key in data['ordered']:
        if key not in tasks:
            continue
        item=tasks[key]
        history=[loaded(t)for t in item['history']]
        j=pc.job(data,key)
        answers=pc.replies(j,key,arm,item['source'],history)
        near=pc.window(j)
        need(len(answers)==min(step,len(near))and (step==0 or history))
        view=pc.ps.ic.inf.view(root,registry,key)
        t=time.perf_counter()
        try:
            record=pc.assess(j,answers,view)
        except Exception:
            record=dict(status='unresolved_error',trace=traceback.format_exc(),
                        elapsed_s=time.perf_counter()-t)
        verdict=record['status']
        nxt={}
        for a in (pc.ARMS if not step else (arm,)):
            try:
                nxt[a]=pc.proceed(j,answers,a,'unknown' if verdict=='unresolved_error'else verdict)
            except Exception:
                nxt[a]=dict(decision='error_stop',trace=traceback.format_exc())
        counts[verdict]+=1
        out[key]=save(path/(key+'.json'),dict(source=item,prior_heights=list(answers.items()),window=near,
                     terminal=record,arm=arm,next=nxt,step=step,start_to_result_s=time.perf_counter()-t))
        if verdict=='unresolved_error':
            print(key,record['trace'][-600:],flush=True)
    need(set(out)==set(tasks))
    save(path/'OUTCOMES.json',dict(request=request,outcomes=out,counts=counts,elapsed_s=time.perf_counter()-start))


if __name__=='__main__':
    ensure_isolated()
    data=pin(sys.argv[3])
    need(data['sha256']==sys.argv[4])
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),data)
