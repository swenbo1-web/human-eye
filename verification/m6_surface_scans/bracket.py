"""Nested, after-the-fact brackets. An unresolved query is never made an infeasibility."""
from fractions import Fraction as F
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,read,save,loaded,verify_sources,ensure_isolated
import coherence_run as pilot
from relative_bound import reprice
import agreement_run as dr
import cones
import intake
import paired_inputs as pi


def next_r(lo,hi,tried):
    # Choose the midpoint of the largest remaining subinterval.
    grid=[lo]+sorted(t for t in tried if lo<t<hi)+[hi]
    length,c=max((b-a,(a+b)/2)for a,b in zip(grid,grid[1:]))
    return c if length>=F(1,4096) else None


def run(root,dep,part):
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    source=pin(root/'coherent01/RESULTS.json')
    old=pin(root/'relative01/RESULTS.json')
    need(old['sha256']=='9d48dcfcdf2141e156ee3238e21c6779edd13eaa446500b8ec1b5d0828fd4562')
    need(source==loaded(old)["origin"])
    verify_sources(loaded(loaded(source)["lock"])['scripts'])
    where=root/part
    where.mkdir()
    lock=save(where/'LOCK.json',dict(prior=source,relative=old,code=pin(Path(__file__)),
              attempts=11,until="max(1/4096,r_lower/32)",sides=512,
              task='sharpness, not additional subjects'))
    all_rows={}
    views={}
    for k,records in sorted(loaded(source)["cases"].items()):
        started=time.perf_counter()
        pair=k.split("-")
        jobs,_,_=dr.pair(root,*pair)
        if pair[0] not in views:
            views[pair[0]]=pi.current(root,pair[0])
        replies={F(r):loaded(p)['status']for r,p in records.items()}
        if k in loaded(old)['cases']:
            tmp=loaded(loaded(old)["cases"][k])
            replies[F(tmp['r'])]=tmp['status']
        replies[F(1)]='excluded'
        possible={}
        for attempt in range(12):
            lo=max(t for t,val in replies.items() if val=='constructed')
            hi=min(t for t,val in replies.items() if val=='excluded')
            need(lo<hi)
            if hi-lo<=max(F(1,4096),lo/32) or attempt==11:
                break
            r=next_r(lo,hi,replies)
            if not r:
                break
            name=k+'_'+str(r.numerator)+'_'+str(r.denominator)
            line=pilot.one(jobs,r,where,name,views[pair[0]],512)
            if line["status"]=="unresolved" and line["native_layout"]["families"]:
                try:
                    p=reprice(pilot.co.Atlas(jobs,r))
                except (ValueError,ArithmeticError)as e:
                    line["extra_fault"]=str(e)
                else:
                    line["relative"]=p
                    if p["upper"]["upper_mm"]<=.021:
                        line["status"]="excluded"
            possible[str(r)]=save(where/(name+'.json'),line)
            replies[r]=line["status"]
        line=dict(queries=possible,included=str(lo),excluded=str(hi),
                  unknown=[str(t)for t,r in replies.items()if r=="unresolved"],
                  ran_s=time.perf_counter()-started)
        print(k,lo,hi,len(possible),len(line['unknown']),round(line['ran_s'],1),flush=True)
        all_rows[k]=save(where/(k+'.json'),line)
    return save(where/"RESULTS.json",dict(lock=lock,cases=all_rows))


if __name__=="__main__":
    ensure_isolated()
    print(run(*(Path(v).resolve(strict=True)for v in sys.argv[1:3]),sys.argv[3]))
