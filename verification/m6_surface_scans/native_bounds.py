"""Ask whether the existing measuring instrument already excludes an extremum.

This is an optional specialization for the explicitly noiseless capture.
The accepted vertices, uncertainty units and keys do not change.
"""
from pathlib import Path
import sys,time,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,sources_lock,verify_sources,ensure_isolated
import numpy as np
import coupling_run as cu
import verify_coupled as vc
from verify_interior import it,ms,rc
import prospect_protocol as pc
import pack

U=rc.S
HALF=U>>21


def contain(lo,hi,inside):
    if not inside:
        return lo,hi
    a=np.float32(lo/U)
    b=np.float32(hi/U)
    if rc.component(a)<lo:
        a=np.nextafter(a,np.float32(np.inf))
    if rc.component(b)>hi:
        b=np.nextafter(b,np.float32(-np.inf))
    left,right=map(rc.component,(a,b))
    need(lo<=left<=right<=hi)
    need(rc.component(np.nextafter(a,np.float32(-np.inf)))<lo)
    need(rc.component(np.nextafter(b,np.float32(np.inf)))>hi)
    return left,right


def tighten(R,answers,scope,stored,query=()):
    obj=copy.copy(R)
    obj.radius=R.radius.copy()
    obj.mean=R.mean.copy()
    for i in scope:
        m,r=R.mean[i],R.radius[i]
        a,b=m-r,m+r
        if i in answers:
            need(m==(U>>20)*answers[i] and HALF<r)
            a,b=m-HALF,m+HALF
        elif i in query:
            codes=pc.ps.alphabet(R.j,i)
            a=(U>>20)*codes[0]-HALF
            b=(U>>20)*codes[-1]+HALF
        a,b=contain(a,b,stored)
        need(m-r<=a<=b<=m+r and (a+b)%(2*it.WIDTH)==0 and (b-a)%(2*it.WIDTH)==0)
        obj.mean[i]=(a+b)//2
        obj.radius[i]=(b-a)//2
    return obj


def earliest(R,tri,data):
    return next((i for i,(w,q)in enumerate(it.candidates())if cu.ts.qualify(R,tri,w,i,data)),None)


def task(R,face,answers,active):
    data=it.pool(R,face)
    test=tighten(R,answers,face,False)
    calibration=earliest(test,face,data)
    stored=tighten(R,answers,face,True)
    closed=earliest(stored,face,data)
    ask=None
    fallback=None
    if closed is None:
        for v in face:
            if v not in active or v in answers:
                continue
            idx=earliest(tighten(R,answers,face,True,[v]),face,data)
            if idx is not None:
                ask=v
                fallback=idx
                break
    return dict(calibrated=calibration,stored=closed,asked=ask,extended=fallback)


def propose(R,answers,old):
    selected={}
    active=pc.ps.ic.mp.nr.ranks((R.j,R.j),[])['nearest']
    extra=[]
    for p,tri in it.missing(R).items():
        if old[str(p)]['available']:
            continue
        info=task(R,tri,answers,active)
        selected[str(p)]=info
        if info['asked']is not None:
            extra.append(info['asked'])
    return dict(tests=selected,extra=sorted(set(extra)),count=len(answers))


def run(root,label):
    out=root/label
    need(out.resolve().parent==root)
    out.mkdir()
    methods=sources_lock([HERE/q for q in ['NATIVE_BOUNDS.md','native_bounds.py','verify_coupled.py','target_steps.py','interior_sites.py']])
    save(out/'STUDY.json',methods)
    prior=ms.io.unbox(HERE/'coupled.json.gz',vc.DIGEST)['cases']
    tests={}
    tick=time.perf_counter()
    for row in ms.cases():
        k=row[0]
        if k in prior:
            tests[k]=propose(it.cr.rs.assemble(row),row[3],prior[k])
            print(k,tests[k]['count'],[[v['calibrated'],v['stored'],v['asked'],v['extended']]
                     for v in tests[k]['tests'].values()],flush=True)
    verify_sources(methods)
    pack.export(out/'calibration.json.gz',dict(schema=1,units='metres',methods=methods,cases=tests,seconds=time.perf_counter()-tick))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
