"""Explore price candidates for contested replacements."""
from pathlib import Path
import sys,os,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import exchange_positive as ep
import slope_prices as sq
import slope_closure as qc
from paths import save,need,pin,loaded,HERE,ensure_isolated,sources_lock,verify_sources

MORE='049fcffedfd58639187f6c6096b7840c19c4d09e9c250ef60141a41595f9a2d7'
io=ep.ui.ls.io


def remaining():
    j,a,r=ep.cases()
    follow=io.unbox(HERE/'exchange_more.json.gz',MORE)
    need(follow['prior']==ep.PRIOR)
    rows={}
    for pos,(u,b) in enumerate(zip(follow['rows'],r,strict=True)):
        need([b[p]for p in ('i','v','x')]==[u[p]for p in ('i','v','x')])
        if u['status']=='open':
            rows[pos]=b
    return j,a,rows


def proposals(j,s,b,cut,n=25,cycles=6):
    v=sq.ex.rp.Envelope(j,s,sq.ex.ag.zero(j))
    sq.ex.fixed(v)
    states,y=sq.lp.instrument(v,b)
    result=[]
    for turn in range(cycles):
        v.lights(states)
        search=sq.Pricing(v,clip=cut)
        w,y,note=search.propose_all(n)
        value,add=sq.lp.candidates(v,states,y,density=turn+23,extra=7)
        result.append(dict(y=y.tolist(),price=w,data=note,loss=float(value),add=add))
        states.extend(add)
        v.probes(sq.ex.stroke.encode(v.j,y),y)
        if not add and turn>2:
            break
    return result


def attempt(j,s,b):
    series=proposals(j,s,b,.045,n=31,cycles=6)
    best=min(series[2:],key=lambda row:row['data']['guess'])
    predicted=best['data']['guess']
    upper=None
    if predicted<=.021003:
        upper=qc.certify(j,s,best['price'],6500,30000,9)
    return dict(series=series,chosen=series.index(best),estimate=predicted,upper=upper)


def run(root,dep,dest):
    j,a,rows=remaining()
    need(dest.parent==root and dest.name.startswith('edges_'))
    methods=sources_lock([HERE/v for v in ('slope_plan.py','slope_prices.py','slope_closure.py','lamp_precision.py')])
    ep.ui.cones.runtime(dep)
    start=time.perf_counter()
    dest.mkdir()
    pins={}
    for i,b in rows.items():
        t=time.perf_counter()
        try:
            entry=attempt(j,ep.switch(a,b),b)
            upper=entry['upper']
            print(i,round((entry['estimate']-.021)*1.e6,3),
                  round(upper['upper_pm']*1.e-6-21000.,3)if upper else None,
                  round(time.perf_counter()-t,2),flush=True)
        except ArithmeticError as exc:
            entry=dict(error=str(exc))
            print(i,entry['error'],flush=True)
        pins[i]=save(dest/(str(i)+'.json'),dict(entry,seconds=time.perf_counter()-t))
    verify_sources(methods)
    print(save(dest/'END.json',dict(rows=pins,prior=MORE,methods=methods,elapsed_s=time.perf_counter()-start)))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    run(q,Path(sys.argv[2]).resolve(),(q/sys.argv[3]).resolve())
