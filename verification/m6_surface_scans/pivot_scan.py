"""Complete finite response alphabet for three post hoc one-point experiments."""
from pathlib import Path
from collections import Counter
from fractions import Fraction as F
import sys,time,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,loaded,read,pin,sources_lock,verify_sources,ensure_isolated
import verify_intent as vi
import surface_stress as ss
import pack

ic=vi.ic
rt=ic.rt
cb=rt.cb
period=ic.mp.PERIOD
MARK='ec084e0e5ed53ff271787119bfeb8b9b1ccbd922461c56cadaff8b2fa773abce'
K='M221v-smooth'
SIDE=1
SELECT=(1548,1837,1868)


def alphabet(j,i):
    v=F(float(j.target[i,2]))
    gap=(cb.EPS-rt.R)/1000
    return list(range(math.ceil((v-gap)*period),1+math.floor((v+gap)*period)))


def inputs():
    a,b,t=vi.inputs()
    need(t[K][SIDE]['prior']['status']=='failure')
    g=ic.setup(a,b,K)
    return a,g[0][SIDE],g[1][SIDE],ic.inf.choices(g[0])


def model(j,answers):
    nodes=list(answers)
    for i,z in answers.items():
        need(type(z)is int and z in alphabet(j,i))
    values=[float(F(answers[i],period)) for i in nodes]
    center=rt.adjusted(j,nodes,values)
    return rt.fr.reading((center,center),nodes,rt.R)


def bound(m,steps):
    layout=cb.Strict(m)
    out=ic.inf.tr.outer(m,2048,layout=layout)
    score=cb.dual(m,out['price'])
    return dict(price=out['price'],upper=score,sharing=layout.enclosures,stress=steps)


def test(j,request,current,sides=512):
    start=time.perf_counter()
    m=model(j,request)
    steps=ss.reduce(m)
    d=bound(m,steps)
    if d['upper']['upper_mm']<=.021:
        return dict(status='excluded',upper=d,elapsed_s=time.perf_counter()-start)
    # The inequalities used to exclude must never be turned into artificial relaxations.
    raw=rt.br.attempt(model(j,request),current,sides)
    result=raw['status']
    if result=='unknown'and 'key'in raw and raw['key']['positions']:
        raw['adverse']=rt.rc.test(m.jobs,list(request),rt.R,raw)
        result=rt.gate(raw)
    return dict(status=result,upper=d,row=raw,elapsed_s=time.perf_counter()-start)


def run(root,dep,label):
    rt.intake.install(read(root/'runtime/DEPLOY.json'))
    rt.cones.runtime(dep)
    path=root/'museum'/label
    need(Path(label).name==label and label.startswith('pivot_'))
    path.mkdir()
    a,j,truth,nodes=inputs()
    prev=pin(root/'INTENT_RECHECK.json')
    need(prev['sha256']==MARK and len(nodes)==63 and set(SELECT)<=set(nodes))
    source=read(root/'museum/response_museum/LOCK.json')['registration']
    need(source['sha256']==a['source'])
    current=ic.inf.view(root,loaded(source),K)
    lock=save(path/'LOCK.json',dict(stamp_ns=time.time_ns(),previous=prev,eligible=nodes,selected=SELECT,
               methods=sources_lock([HERE/'PIVOT.md']+list(HERE.glob('*.py')))))
    other={i:round(float(truth.target[i,2])*period)for i in nodes if i not in SELECT}
    results={}
    for case,query in [('initial',{}),('other',other)]:
        record=test(j,query,current)
        results[case]=record
        save(path/(case+'.json'),record)
        print(case,record['status'],record['upper']['upper']['upper_mm'],flush=True)
    for v in SELECT:
        rows={}
        for code in alphabet(j,v):
            d=test(j,{v:code},current)
            save(path/(str(v)+'_'+str(code)+'.json'),d)
            rows[str(code)]=d
        results[str(v)]=rows
        print(v,Counter(z['status']for z in rows.values()),flush=True)
    verify_sources(loaded(lock)['methods'])
    mark=save(path/'RESULTS.json',dict(lock=lock,cases=results))
    pack.export(path/'pivot.json.gz',dict(schema=1,units='metres',prior=vi.DIGEST,
              source=mark['sha256'],cases=results))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
