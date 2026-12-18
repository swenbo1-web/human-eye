"""Preserve completed branches. A certificate with zero lamp prices is geometric.

The verifier expects a nonempty list of light conditions. In the zero
case insert a valid direction with exactly zero multiplier. No other
change to objective, search or acceptance. Record the original exception.
"""
from pathlib import Path
import sys,time
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,read,pin,save,loaded,sources_lock,verify_sources,ensure_isolated
import single_exchange as old


def remaining(root,dep,sub,prev):
    need(Path(sub).name==sub and sub.startswith('replacement_'))
    folder=root/sub
    folder.mkdir()
    prior=root/prev
    config=pin(prior/'PLAN.json')
    plan=loaded(config)
    verify_sources(plan['methods'])
    j,a,key,w,tasks=old.inputs()
    need(plan['tasks']==list(map(list,tasks)))
    methods=plan['methods']|sources_lock([HERE/'single_resume.py'])
    rows=[]
    before={}
    phases=Counter()
    todo=[]
    for i,v,x in tasks:
        label=f'{i}_{v}_{x}.json'
        if (prior/label).is_file():
            p=pin(prior/label)
            h=loaded(p)
            need((i,v,x)==(h['i'],h['v'],h['x']))
            rows.append(p)
            phases[h['status']]+=1
            if h['status']=='constructed':
                before[i,v]=h['trial']['key']
        else:
            todo.append((i,v,x))
    need(len(rows)==15 and todo[0]==(699,889,-340))
    receipt=save(folder/'PLAN.json',dict(unchanged=rows,earlier=config,todo=todo,methods=methods,
          original_error='shade_ceiling.Bound required nonempty images. 102 faces, 0 nonzero image weights.'))
    calls=[]
    class Nonempty(old.ui.br.pre.rp.Envelope):
        def optimize(self,*args,**kw):
            witness,x,trace=super().optimize(*args,**kw)
            if not witness['images']:
                calls.append(len(trace))
                witness['images']=[dict(weight=0.,point=[0,0,1],samples=[])]
            return witness,x,trace
    old.ui.br.pre.rp.Envelope=Nonempty
    start=time.perf_counter()
    old.ui.cones.runtime(dep)
    old.ui.ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=old.ui.ex.post.live(root,old.ui.CASE)
    pool=old.ui.br.pre.initial(j,a,key,w)
    for i,v,x in todo:
        tick=time.perf_counter()
        calls.clear()
        r=old.choose(j,a,key,w,pool,i,v,x,view,before.get((i,v)))
        if r['status']=='constructed':
            before[i,v]=r['trial']['key']
        path=save(folder/f'{i}_{v}_{x}.json',dict(r,i=i,v=v,x=x,zero=calls,seconds=time.perf_counter()-tick))
        rows.append(path)
        phases[r['status']]+=1
        if len(rows)%8==0 or r['status']=='open':
            print(i,v,x,len(rows),dict(phases),round(time.perf_counter()-start,2),flush=True)
    out=old.export(folder,rows,methods)
    save(folder/'END.json',dict(plan=receipt,counts=dict(phases),elapsed_s=time.perf_counter()-start,output=out))
    return out


if __name__=='__main__':
    ensure_isolated()
    print(remaining(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3],'replacement_001'))
