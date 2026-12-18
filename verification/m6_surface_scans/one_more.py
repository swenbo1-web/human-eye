"""Complete the choices by including every possible reply at 850 itself."""
import os,sys,time
from pathlib import Path
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,pin,save,read,loaded,sources_lock,verify_sources,ensure_isolated
import verify_partition as vp

ui=vp.bit.ui
ls=vp.ls
io=vp.io
PRIOR='3dc56c4db93662ea46e10924dfd32ce48c3a43aa617079be70d2b11e8afd992a'
ID=850


def calibration():
    j,a,_,_,_=ui.br.inputs()
    del a[ID]
    cases=io.unbox(HERE/'shares.json.gz',vp.GROUP)
    options={e['i']:dict(relation=e['condition'],key=e['key'])for e in cases['proposals']if e['v']==ID}
    need({i:p['relation']for i,p in options.items()}=={834:[-1,-327],849:[1,-1000]})
    return j,a,options


def run(root,dep,dest):
    need(dest.parent==root and dest.name.startswith('untouched_'))
    dest.mkdir()
    t=time.perf_counter()
    need(pin(root/'PARTITION_RECHECK.json')['sha256']==PRIOR)
    j,a,options=calibration()
    grid=ls.pc.ps.alphabet(j,ID)
    names=sources_lock([HERE/f for f in ('ONE_MORE.md','one_more.py','lamp_branches.py','relief_exchange.py')])
    head=save(dest/'PLAN.json',dict(plan=names,prior=PRIOR,allowed=grid,selected=options,already=sorted(a.items())))
    ui.cones.runtime(dep)
    # Reference for prices only. A proposed witness is checked against the
    # 15 answers plus the hypothetical 16th value, never the original 16th.
    _,original,key,w,_=ui.br.inputs()
    pool=ui.br.pre.initial(j,original,key,w)
    items={}
    for tick in grid:
        start=time.perf_counter()
        v=ui.br.pre.fit(j,a,key,{ID:tick},w,pool)
        record,series=ui.br.selection(v,pool)
        need(v.answers==a|{ID:tick})
        if series is not None:
            record['status']='open'
        items[tick]=save(dest/f'{tick}.json',dict(record,seconds=time.perf_counter()-start))
        print(tick,record['status'],record.get('bound',{}).get('upper_pm'),flush=True)
    verify_sources(names)
    end=save(dest/'END.json',dict(head=head,tests=items,elapsed_s=time.perf_counter()-t))
    path=dest/'untouched.json.gz'
    ui.pack.export(path,dict(schema=1,units='metres',source=end['sha256'],rows={k:loaded(p)for k,p in items.items()}))
    print(pin(path))


if __name__=='__main__':
    ensure_isolated()
    root=Path(sys.argv[1]).resolve()
    run(root,Path(sys.argv[2]).resolve(),(root/sys.argv[3]).resolve())
