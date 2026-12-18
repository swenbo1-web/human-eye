"""Propose and verify a single-light obstruction for one already-seen W arm."""
from pathlib import Path
import sys,time,os
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import HERE,need,save,verify_sources,sources_lock,pin,ensure_isolated
import radiance_price as rp
import shade_ceiling as sc
import lighting_sources as ls
import pack

CASE='X382v-base'
LEFT=(-11,0,4)
GY=21_000_000_000


def previous(name,j):
    item=ls.S if name.startswith('P')else ls.F
    arm='H'
    if name in ('X113v-split',CASE):
        item=ls.W
        arm='W'
    d=ls.io.unbox(HERE/item[0],item[1])
    history=d['histories'][name]
    entry=d['measurements'][(history if arm=='W'else history[arm])[-1]]
    return ls.io.key(j.xyz,entry['evidence']['row']['key'])


def make(j,ans,key):
    # Post-hoc choice of a target from one unsuccessful corrective path.
    # A fixed Blender light replaces the optimizing slope. The adopted
    # witness is public and can be verified without this search.
    _,samples,keys=rp.hunt(j,ans,key,17,.00014,'point')
    pr=rp.Envelope(j,ans,key,cap='original')
    pr.probes(keys[-1],None)
    pr.lights([dict(samples[9],point=list(LEFT))])
    cells=pr.sample(384,12)
    history=[]
    for _ in range(3):
        rec,move,h=pr.optimize(cells,cap=50,maximum=1.)
        history.append(h)
        new=.5*(pr.probe+move)
        pr.probes(keys[-1],new)
    return rec,dict(states=samples,priced=history)


def prove(j,ans,witness):
    q=sc.Bound(j,ans,witness)
    img,=q.images
    need(img[0]==LEFT)
    result=q.certify(350000,3500,7)
    need(0<=result['upper_pm']<GY)
    result.update(positive_price=img[2],price_den=sc.M,
                  minimum_worsening_pm2=(GY-result['upper_pm'])*sc.M//img[2])
    return result


def run(root,dep,sub):
    need(sub.startswith('beam_')and Path(sub).name==sub)
    rp.cones.runtime(dep)
    out=root/sub
    out.mkdir()
    j,ans,on,_=ls.strokes()[CASE]
    y=previous(CASE,j)
    need(np.array_equal(ls.io.endpoint(j,y),on[:,2]))
    files=sources_lock([HERE/name for name in ('beam_case.py','slope_hull.py','shade_ceiling.py',
         'beam_audit.py','radiance_price.py','light_adjust.py','lighting_sources.py')])
    t0=time.perf_counter()
    w,log=make(j,ans,y)
    step=time.perf_counter()
    result=prove(j,ans,w)
    print(result['upper_pm'],result['minimum_worsening_pm2'])
    verify_sources(files)
    record=save(out/'RECORD.json',dict(files=files,search=log,witness=w,bound=result,
                     search_seconds=step-t0,verify_seconds=time.perf_counter()-step))
    pack.export(out/'beam.json.gz',dict(schema=1,units='metres',case=CASE,input=ls.W[1],
                witness=w,bound=result,origin=record['sha256']))
    return pin(out/'beam.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
