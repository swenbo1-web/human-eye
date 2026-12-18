"""W. Pin every optional replacement address list before X target creation."""
from pathlib import Path
import sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,verify,pin,save,read,need,loaded,sources_lock,verify_sources,ensure_isolated
import relocate
import alternate_claim as ac
import audit_fast
import prospect_protocol as pc
import pack


def build(root,dep,approval):
    need(root.name=='x')
    h=root/'prospect'
    manifest=pin(h/'screen_001/APPROVED.json')
    need(manifest['sha256']==approval)
    ready=loaded(manifest)
    src=ready['trial']
    verify_sources(src['methods'])
    stamp=src['prior']
    need(loaded(stamp)['files']['verification/m6_surface_scans/ALTERNATE.md']==pin(HERE/'ALTERNATE.md')['sha256'])
    gate=loaded(ready['screen'])
    archive=gate['pack']
    fixed=audit_fast.unpack(verify(archive),archive['sha256'])
    chart=src['charts']
    a=pc.io.unbox(verify(chart),chart['sha256'])
    need(fixed['order']==a['ordered']and fixed['chart']==chart['sha256'])
    need(fixed['stopped']==gate['disposition']and set(fixed['stopped'])==set(ready['independent']['bounds_pm']))
    need(not(h/'response_prospect').exists())
    path=h/'alternate_plans'
    path.mkdir()
    pc.ps.rt.cones.runtime(dep)
    mark=save(path/'LOCK.json',dict(screen=manifest,source=chart,
            rules=sources_lock([HERE/'ALTERNATE.md']+list(HERE.glob('*.py'))),
            gate=archive,stopped=fixed['stopped'],time_ns=time.time_ns()))
    plans={}
    rows={}
    arm={}
    tic=time.perf_counter()
    for k in fixed['stopped']:
        j=pc.job(a,k)
        first=fixed['records'][k]
        t=time.perf_counter()
        try:
            plan=relocate.decide(j,first['receipt'])
        except Exception as exc:
            plan=dict(failed=type(exc).__name__,seconds=time.perf_counter()-t)
            save(path/(k+'_ATTEMPT.json'),dict(trace=traceback.format_exc()))
        stored=save(path/(k+'_FORECAST.json'),plan)
        t=time.perf_counter()
        if 'failed' in plan:
            checked=dict(proposed=None,failure=plan['failed'])
        else:
            checked=ac.verify(j,first,plan)
        elapsed=time.perf_counter()-t
        if checked['proposed']:
            arm[k]=checked['proposed']
        rows[k]=dict(plan=plan,checked=checked,audit_s=elapsed)
        plans[k]=save(path/(k+'.json'),dict(report=stored,audit=checked,checked_s=elapsed))
        print(k,'read'if k in arm else 'no recommendation',round(plan['seconds'],3),flush=True)
    seconds=time.perf_counter()-tic
    need(not(h/'response_prospect').exists())
    verify_sources(loaded(mark)['rules'])
    note=save(path/'ALL.json',dict(order=fixed['stopped'],raw=plans,lock=mark,duration=seconds))
    file=path/'alternate.json.gz'
    pack.export(file,dict(schema=1,units='metres',stage='before_extra_info',
             chart=chart['sha256'],screen=archive['sha256'],cases=rows,prior=note['sha256'],elapsed_s=seconds))
    return save(path/'ISSUED.json',dict(raw=note,windows=arm,archive=pin(file),time_ns=time.time_ns()))


if __name__=='__main__':
    ensure_isolated()
    print(build(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
