"""Tight near-threshold cases only. Keep all first attempts and numerical failures."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,read,pin,save,loaded,sources_lock,verify_sources,ensure_isolated
import single_exchange as one
import numpy as np

PRIOR='98f55e28f23e434486b1707b39a17bb3a27a3d2a75b248385cc7e86f6aa9a94d'
ui=one.ui


def cases():
    s=ui.ls.io.unbox(HERE/'exchange.json.gz',PRIOR)
    j,a,_,_,tasks=one.inputs()
    need(tasks==[(q['i'],q['v'],q['x'])for q in s['rows']])
    return j,a,[p for p in s['rows']if p['status']=='open']


def switch(a,b):
    t=a|{b['i']:b['x']}
    del t[b['v']]
    need(len(t)==16)
    return t


def explore(j,s,view,prior):
    base=prior['probe']
    w=dict(images=[dict(point=h)for h in prior['light']])
    records=[]
    for off in [0.,-.000002,.000003]:
        row=ui.inside(j,s,view,w,np.array(base),off,steps=24)
        records.append(row)
        if row['status']=='constructed':
            return dict(status='constructed',trial=row['result'],attempts=records)
        if row['solve'][-1]['objective']<-.0000025:
            break
    return dict(status='open',attempts=records)


def check(root,dep,sub):
    need(Path(sub).name==sub and sub.startswith('solve_exchange_'))
    dst=root/sub
    dst.mkdir()
    before=time.perf_counter()
    methods=sources_lock([HERE/n for n in ('exchange_positive.py','single_exchange.py','lamp_interior.py',
                     'lighting_balance.py','height_proof.py','audit_lamp.py')])
    j,a,controls=cases()
    need(len(controls)==14)
    ui.cones.runtime(dep)
    ui.ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=ui.ex.post.live(root,ui.CASE)
    output=[]
    for n,p in enumerate(controls):
        i,v,x=(p[k]for k in ['i','v','x'])
        t=time.perf_counter()
        r=explore(j,switch(a,p),view,p)
        output.append(save(dst/f'{n}.json',dict(r,i=i,v=v,x=x,seconds=time.perf_counter()-t)))
        print(i,v,x,r['status'],round(1e6*r['attempts'][-1]['solve'][-1]['objective'],3),
                          round(time.perf_counter()-before,2),flush=True)
    verify_sources(methods)
    index=save(dst/'END.json',dict(rows=output,elapsed_s=time.perf_counter()-before,methods=methods))
    f=dst/'exchange_more.json.gz'
    ui.pack.export(f,dict(schema=1,units='metres',prior=PRIOR,source=index['sha256'],rows=[loaded(q)for q in output]))
    return pin(f)


if __name__=='__main__':
    ensure_isolated()
    print(check(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
