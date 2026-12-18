"""A post-disclosure classification of one-for-one exchanges.

Every 16-address move is subject to at least all tests for the same
responses with the removed address restored. Hence a rejected 17-address
extension eliminates 16 swaps, with no extrapolation to other responses.
"""
from pathlib import Path
from collections import Counter
import sys,os,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,pin,loaded,read,verify_sources,sources_lock,ensure_isolated
import verify_exposures as ev
import lamp_owner as owner
import relief_exchange as ex
import pack,numpy as np

OBS='db55460a27f266abd8b5fd6e359240563bc4ac1b04b43713ec98d0960d40d44f'
K=ev.CASE


def cells():
    book=ev.pre.original()
    j,ans,key,t,_,rows=book
    shot=ev.checked_inputs()[-1]['cases']['swap']
    old=set(ans)
    extra=owner.EXTRA
    one=shot['ids']
    need(len(one)==16 and set(one)-old=={extra})
    tick=round(float(t.target[extra,2])*(1<<20))
    return j,ans,key,t,shot,tick


def drop_one(j,ans,i,tick,view,shot):
    fresh={q:u for q,u in ans.items()if q!=i}
    fresh[owner.EXTRA]=tick
    effort=ex.post.Issue(j,fresh,ex.ag.zero(j),view,3,'original')
    witness=shot['result']['trial']
    h=ev.io.key(j.xyz,witness['row']['key'])
    note,record=effort.reason(h)
    if record:
        return dict(status='constructed',trial=record,same=note)
    v,series,meta=ex.propose(j,fresh,steps=7)
    val,w,y=min(series,key=lambda x:x[0])
    if val<.02135:
        bound=ex.exterior(j,fresh,w,400000,1800,6)
        if bound['upper_pm']>ev.GY and val<.021:
            bound=ex.exterior(j,fresh,w)
        if bound['upper_pm']<=ev.GY:
            return dict(meta,status='excluded',bound=bound,witness=w,same=note)
    import lamp_refine
    trial,history=lamp_refine.dyadic(v,series[-1][2],effort)
    if trial:
        return dict(meta,trial=trial,status='constructed',same=note,attempts=history)
    return dict(meta,status='open',same=note,attempts=history,witness=w)


def run(root,dep,sub):
    need(Path(sub).name==sub and sub.startswith('all_swaps_'))
    subject=pin(root/'EXPOSURES_RECHECK.json')
    need(subject['sha256']==OBS)
    valid=loaded(subject)
    need(valid['only']==[owner.EXTRA])
    j,ans,key,t,shot,tick=cells()
    out=root/sub
    out.mkdir()
    methods=sources_lock([HERE/name for name in ('relief_exchange.py','lamp_refine.py','lamp_owner.py',
                          'lamp_swaps.py','shade_ceiling.py','lighting_sources.py','radiance_price.py')])
    plan=save(out/'METHOD.json',dict(posthoc=True,methods=methods,delivered=subject,
              fixed_insert=owner.EXTRA,full_set=sorted(ans)))
    ev.pre.rp.cones.runtime(dep)
    ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=ex.post.live(root,K)
    begin=time.perf_counter()
    records={}
    for i in sorted(ans):
        if i==owner.DROP:
            continue
        t0=time.perf_counter()
        data=drop_one(j,ans,i,tick,view,shot)
        records[i]=save(out/(str(i)+'.json'),dict(data,elapsed_s=time.perf_counter()-t0))
        print(i,data['status'],data.get('bound',{}).get('upper_pm'),round(time.perf_counter()-t0,3),flush=True)
    verify_sources(methods)
    stamp=save(out/'SUMMARY.json',dict(plan=plan,tests=records,elapsed_s=time.perf_counter()-begin))
    pack.export(out/'swaps.json.gz',dict(schema=1,units='metres',source=stamp['sha256'],prior=ev.W,
                    added=owner.EXTRA,outcomes={str(k):loaded(r)for k,r in records.items()}))
    return pin(out/'swaps.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
