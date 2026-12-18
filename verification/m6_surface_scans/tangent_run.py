"""Refine proportional obstructions at the open intervals only."""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import HERE,pin,save,need,sources_lock,verify_sources,ensure_isolated
import several as ms,scalar_panels as pn
import sky_challenge as sc,pack

OLD='aac9418c932dcdf2a683a5d98184cf0f1d08c7e0e0c3b849c0485e6607a27a79'


def examine(row,markers):
    obs=markers[:]
    for i in range(32):
        result=pn.certify(row,obs)
        if result['status']=='excluded':
            ids=sorted(set(q[-1]for q in result['panels']))
            for q in result['panels']:
                q[-1]=ids.index(q[-1])
            return dict(result=result,witnesses=[obs[z]for z in ids],attempts=i)
        if i==31:
            break
        s=result['location']
        j=row[2]
        y=j.xyz+s*(row[4]-j.xyz)
        o=row[:4]+(y,)+row[5:]
        alt=None
        for trial in range(3):
            picks=[qn['flags']for qn in obs[-6:]]
            t=sc.choose(o,3,picks,seed=i+trial*1000)['record']
            if alt is None or t['value']<alt['value']:
                alt=t
            if alt['value']<-1.e-5:
                break
        if alt['value']>=0.:
            break
        obs.append(dict(flags=alt['flags'],lights=alt['lights']))
        print(row[0],len(obs),s,alt['value'],flush=True)
    return dict(result=result,witnesses=obs,attempts=i)


def run(q,d):
    need(q==d.parent and d.name.startswith('tangent_'))
    d.mkdir()
    before=ms.io.unbox(HERE/'uniform.json.gz',OLD)['cases']
    bundle=sources_lock([HERE/f for f in ['tangent_run.py','scalar_panels.py','uniform_lamp.py']])
    head=save(d/'START.json',dict(source=OLD,bundle=bundle))
    records={}
    for row in ms.cases():
        k=row[0]
        if k not in before:
            continue
        data=examine(row,before[k]['witnesses'])
        result=data['result']
        if result['status']=='excluded':
            pn.verify(row,data['witnesses'],result)
        records[k]=data
        save(d/(k+'.json'),data)
        print(k,result['status'],len(result.get('panels',[])),flush=True)
    verify_sources(bundle)
    f=d/'panels.json.gz'
    pack.export(f,dict(schema=1,units='metres',prior=OLD,cases=records,source=head['sha256']))
    print(pin(f))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    run(q,q/sys.argv[2])
