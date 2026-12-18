"""Numerical study. Receives only the signed point-height arrays for each request."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,read,loaded,pin,save,verify,ensure_isolated
import response_trial as rt
import next_read as nr

ARMS=['nearest','largest','conditional']


def step(jobs,current,payload):
    t=time.perf_counter()
    ids=payload['ticket']['ids']
    updated=rt.pending(jobs,payload['values'],payload['ticket'])
    row=rt.replan(updated,ids,current)
    return dict(geometry=row,status=rt.gate(row),seconds=time.perf_counter()-t)


def offer(jobs,payload,rule,new):
    t=time.perf_counter()
    ids=payload['ticket']['ids']
    updated=rt.pending(jobs,payload['values'],payload['ticket'])
    options=nr.ranks(updated,ids)
    if rule in options:
        prediction=dict(top=options[rule][:new])
    else:
        need(rule=='conditional')
        prediction=nr.pick(updated,ids,new)
    chosen=prediction['top']
    need(len(set(chosen))==len(chosen)==new and set(chosen)<=set(options['nearest']))
    return dict(rule=rule,prediction=prediction,measure=ids+chosen,seconds=time.perf_counter()-t)


def main(root,dep,op,request):
    args=loaded(request)
    # No access to actual motion outcomes or full trial references.
    rows=loaded(args['data'])
    need(args['prior']==rt.rc.READING)
    rt.cones.runtime(dep)
    jobs,_=rt.baseline()
    if op=='answer':
        rt.intake.install(read(root/'runtime/DEPLOY.json'))
        current=rt.u.snapshot(root,rt.TAG)
    out=Path(request['path']).parent/op
    out.mkdir()
    index={}
    for k,payload in rows.items():
        need(Path(k).name==k)
        if op=='select':
            item=offer(jobs,payload,args['rules'][k],args['count'])
        else:
            need(op=='answer')
            item=step(jobs,current,payload)
        index[k]=save(out/(k+'.json'),item)
        print(k,item.get('status',item.get('measure')),round(item['seconds'],3),flush=True)
    save(out/'LOCKED.json',dict(request=request,items=index,end_ns=time.time_ns()))


if __name__=='__main__':
    ensure_isolated()
    req=pin(sys.argv[4])
    need(req['sha256']==sys.argv[5])
    main(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3],req)
