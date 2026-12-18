"""Reconcile the first numerical attempts with reproducible proof trees."""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,HERE,loaded,read,save,ensure_isolated,sources_lock,verify_sources
import slope_plan as sp
import edge_design as ed
import numpy as np

ep=sp.ep
ui=ep.ui
PARENT='7b35319ed24c78f4cbda177c98e370fedb4db417a118984d5f2317c4219b90e5'


def baseline(root):
    prior=pin(root/'edges_001/END.json')
    need(prior['sha256']==PARENT)
    doc=loaded(prior)
    need(doc['prior']==sp.MORE)
    return {int(k):loaded(v)for k,v in doc['rows'].items()}


def solve(j,s,b,prior,route,clip=.008,passes=4,trials=22):
    v,states,y=ed.initial(j,s,b,prior)
    order=[]
    for t,result in enumerate(ed.iterations(v,states,passes,route,clip,trials)):
        order.append(result)
    return v,order


def verify(v,series,route,idx=0,settings=(5500,16000,6)):
    def score(r):
        return r['data']['guess']
    note=sorted(series,key=score)[idx]
    row,details=ed.check(v,note['price'],np.array(note['y']),route,settings)
    return row


def first(root,dep,sub):
    need(sub.parent==root and sub.name.startswith('resolve_edges_'))
    sub.mkdir()
    start=time.perf_counter()
    methods=sources_lock([HERE/n for n in ('edge_design.py','edge_cover.py','exchange_tree.py',
            'slope_plan.py','slope_prices.py','terminator.py','verify_twilight.py')])
    base=baseline(root)
    j,a,left=sp.remaining()
    ui.cones.runtime(dep)
    trees={}
    receipts={}
    for i in [0,2,3,4,7,10]:
        b=left[i]
        s=ep.switch(a,b)
        other=base[i]
        if i==3:
            v,series=solve(j,s,b,other,())
            receipts[str(i)]=save(sub/'retried.json',dict(series=series))
        else:
            v,_,_=ed.initial(j,s,b,other)
            series=[other['series'][other['chosen']]]
        opt=(800,18000,6)if i==0 else (14500,10000,6)
        note=verify(v,series,(),settings=opt)
        value=note['bound']['upper_pm']
        print(i,value,round(time.perf_counter()-start,2),flush=True)
        receipts[str(i)+'_proof']=save(sub/(str(i)+'.json'),note)
        if value<=21_000_000_000:
            trees[i]=note
    verify_sources(methods)
    record=save(sub/'END.json',dict(sources=methods,parent=PARENT,items=receipts,seconds=time.perf_counter()-start))
    f=sub/'exchange_root.json.gz'
    ui.pack.export(f,dict(schema=1,units='metres',source=record['sha256'],trees=trees,prior=sp.MORE))
    print(pin(f))


if __name__=='__main__':
    ensure_isolated()
    root=Path(sys.argv[1]).resolve()
    first(root,Path(sys.argv[2]).resolve(),(root/sys.argv[3]).resolve())
