"""Swap knowledge about the free and fixed parts without moving permissions."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,read,loaded,need,ensure_isolated,sources_lock,verify_sources
import proof_io as io
import verify_ribs as vr
import ribs as rb
import band_run as br
import band_finish as ext
import certified_band as cb
import transition_search as tr
import pack
import uncertainty_run as ur
import cones
import intake

LABELS={'H':'horizontal','V':'vertical'}


def masks(j):
    free=set(j.free.tolist())
    region=set(j.patch.ravel().tolist())
    edge=set(j.tri[j.actual_faces].ravel().tolist())-free
    fixed=region-free
    need(edge<=fixed)
    known={}
    for t,label in LABELS.items():
        w,stats=rb.subspace(j,rb.PRIMARY+rb.POLICIES[label])
        need(stats['latent']==0)
        known[t]=region.intersection(w)
    m={a+b:((known[a]&free)|(known[b]&fixed))for a in LABELS for b in LABELS}
    return [free,edge,fixed-edge],m


def cross(jobs,view,pins):
    m=cb.Band(jobs,pins)
    d=br.attempt(m,view)
    if d['status']=='unknown'and d.get('proof',{}).get('energy'):
        side=min((a['proof']['margin_mm4'],i)for i,a in enumerate(d['proof']['energy']))[1]
        field=ext.field(m,side,io.key(jobs[0].xyz,d['key']))
        test,info=ext.shifted(jobs,pins,side,field)
        price=tr.outer(test,4096,cb.Strict(test))['price']
        upper=cb.dual(test,price)
        d['refined']=dict(field=field,side=side,price=price,upper=upper,info=info)
    return d


def inputs():
    before=io.unbox(HERE/'ribs.json.gz',vr.BULK)['cases']
    added=io.unbox(HERE/'ribs_close.json.gz',vr.CLOSE)['cases']
    for k,jobs,v in ur.inputs():
        result={}
        for key,label in LABELS.items():
            r=before[k][label]
            if r['status']=='unknown':
                r=added[k+'_'+label]
            need(r['status']in ('constructed','excluded'))
            result[key+key]=r['status']=='constructed'
        yield k,jobs,result


def run(root,dep,which):
    need(Path(which).name==which and which.startswith("direction_"))
    out=root/which
    out.mkdir()
    methods=sources_lock([HERE/'DIRECTION.md']+list(HERE.glob("*.py")))
    lock=save(out/'LOCK.json',dict(started=time.time_ns(),method=methods,main=vr.BULK,closed=vr.CLOSE))
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    rows={}
    start=time.perf_counter()
    for k,jobs,prior in inputs():
        if prior['HH']==prior['VV']:
            continue
        groups,known=masks(jobs[0])
        view=ur.snapshot(root,k)
        note={x:cross(jobs,view,known[x])for x in ['HV','VH']}
        rows[k]=save(out/(k+'.json'),note)
        print(k,*[len(known[x])for x in note],*[r['status'][0]for r in note.values()],flush=True)
    verify_sources(methods)
    receipt=save(out/'RESULTS.json',dict(lock=lock,elapsed=time.perf_counter()-start,rows=rows))
    pack.export(out/'direction.json.gz',dict(schema=1,units='metres',source=receipt['sha256'],
        cases={k:loaded(p)for k,p in rows.items()}))
    return receipt


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
