"""Secondary evidence plans at the original cost and at full suggested density."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,sources_lock,verify_sources,loaded,save,read,need,pin
import proof_io as io
import band_run as br
import ask_run as first
import certified_band as cb
import pack
import intake
import cones
import uncertainty_run as ur
from finite_search import Precise

ASK='1b1c439d7850878485749fb460a47fe39ccb23aa1223ca5afa577c1ad67cc6cb'


def choices(jobs,prior,new):
    grid=first.positions(jobs,prior)['P']
    other=first.positions(jobs,new)['P']
    size=len(grid)
    result=list(dict.fromkeys(other+grid))[:size]
    need(len(result)==size)
    return result,other


def proposal(dest,k,jobs,level):
    tag=dest/(k+'_level'+str(level)+'.json')
    if tag.exists():
        return pin(tag)
    t=time.perf_counter()
    plan=Precise(jobs,level).evaluate()
    return save(tag,dict(**plan,seconds=time.perf_counter()-t))


def solve(dest,k,jobs,v,given,old):
    replay={frozenset(ids['pins']):arm for arm,ids in given.items()}
    prices={a:proposal(dest,k,jobs,i)for a,i in [('F',0),('M',2)]}
    masks={}
    for a,p in prices.items():
        matched,own=choices(jobs,old,loaded(p))
        masks[a]=matched
        if a=='M':
            masks['all']=own
    new={}
    for a,ids in masks.items():
        target=frozenset(ids)
        if target in replay:
            record=dict(pins=ids,source=replay[target])
        else:
            started=time.perf_counter()
            m=cb.Band(jobs,ids)
            result=br.attempt(m,v)
            record=dict(pins=ids,seconds=time.perf_counter()-started,**result)
        new[a]=record
        replay.setdefault(target,a)
    return dict(prices=prices,tests=new)


def run(root,dep,which,resume=None):
    need(which.startswith('precise_')and Path(which).name==which)
    out=root/which
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    firstdata=io.unbox(HERE/'ask.json.gz',ASK)['cases']
    prices=io.unbox(HERE/'prices.json.gz',first.PRICES)['cases']
    if resume is None:
        out.mkdir()
        methods=sources_lock([HERE/'REPRICE.md']+list(HERE.glob("*.py")))
        note=save(out/'LOCK.json',dict(method=methods,levels=[0,2],raw=ASK,price=first.PRICES,
             started=time.time_ns(),posthoc=True))
    else:
        note=pin(out/'LOCK.json')
        need(note['sha256']==resume)
        methods=loaded(note)['method']
        verify_sources(methods)
    mapping={}
    start=time.perf_counter()
    for k,jobs,key in ur.inputs():
        tag=out/(k+'.json')
        if tag.exists():
            mapping[k]=pin(tag)
            continue
        view=ur.snapshot(root,k)
        result=solve(out,k,jobs,view,firstdata[k],prices[k])
        mapping[k]=save(tag,result)
        print(k,*[(loaded(p)['proof']['minimum'],len(loaded(p)['priority']))for p in result['prices'].values()],
            [a.get('status',a.get('source'))for a in result['tests'].values()],round(time.perf_counter()-start,2),flush=True)
    verify_sources(methods)
    record=save(out/'RESULTS.json',dict(plan=note,rows=mapping,time_s=time.perf_counter()-start,resume=resume))
    data={k:loaded(p)for k,p in mapping.items()}
    for r in data.values():
        r['prices']={k:loaded(p)for k,p in r['prices'].items()}
    pack.export(out/'precise.json.gz',dict(schema=1,units='metres',source=record['sha256'],cases=data))
    return record


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),*sys.argv[3:]))
