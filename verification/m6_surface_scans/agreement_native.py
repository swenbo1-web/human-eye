"""Numerical feasibility on pinned pairs. Separate, private Blender verification on just two scratch charts."""
from pathlib import Path
import sys
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (need,save,pin,verify,read,loaded,hashed,sources_lock,verify_sources,HERE,ensure_isolated)
import agreement as ag
import agreement_bound as cert
import paired_inputs as inputs
import bench
import cones
import contact
import intake
import normal_run
import stroke_run


def method():
    sources=normal_run.method()
    sources.update(sources_lock([HERE/p for p in ("agreement.py","agreement_bound.py","COMMON.md",
             "scope_shift.py","cross_measure.py","paired_inputs.py","agreement_run.py","agreement_tests.py")]))
    return sources


def pair(root,site,tag):
    if tag=='cross':
        fk=inputs.targets(root,site)
        if not set('QT')<=set(fk):
            return None
        opts=[fk[n]for n in 'QT']
    else:
        opts=['base',tag]
    return tuple(zip(*(inputs.retrieve(root,site,k)for k in opts)))


def physical(root,source,h,destination):
    decision=pin(root/source/'DECISIONS.json')
    need(decision['sha256']==h)
    collection=loaded(decision)
    lock=loaded(collection['lock'])
    verify_sources(lock['files'])
    out=root/destination
    out.mkdir()
    first=root/"common_native01/G13-split"
    need(not list(first.glob("*.blend")) and not (first/"PREVIEW.json").exists())
    results={}
    for c in ('G','H'):
        candidates=[(key,t) for key in sorted(inputs.index(root)) if key[0]==c for t in ('split','smooth')
                    if loaded(collection['cases'][key+'-'+t])['status']=='common']
        if not candidates:
            continue
        k,t=candidates[0]
        tag=k+'-'+t
        entry=collection['cases'][tag]
        row=loaded(entry)
        jobs,keys,prior=pair(root,k,t)
        j=jobs[0]
        need(np.array_equal(jobs[0].free,jobs[1].free))
        with np.load(verify(row['motion']),allow_pickle=False) as z:
            y=ag.zero(j)
            need(np.array_equal(z['vertices'],j.free))
            y[j.free]=z['D']
        need(ag.state(jobs,y)==row['state'])
        for b,p in zip(jobs,row['per_target']):
            need(cert.gain(b,y)==p and p['verified_mm']>ag.TAU)
        need(cert.upper(jobs,row['charges'])==row['upper'])
        plan=bench.inputs(root,k,read(root/'NATIVE_LOCK.json'),dict(keys=row['motion'],stats=row['state']))
        need(plan['site']==k)
        plan.update(pair_label=tag,source=entry,selection='common_pair_uses_D_slot',second=t)
        host=bench.one(root,out/tag,tag,decision,plan)
        stats=bench.assess(host)
        endpoint=j.xyz.astype('<f4')
        endpoint[:,2]=evaluate_native(j.xyz[:,2],y)
        need(hashed(endpoint.tobytes())==stats['arms']['D']['world_sha256'])
        other=read((root if c=='G' else root/'transfer')/'trial01'/k/'sources'/t/'SOURCE.json')
        other_views={}
        cold=loaded(loaded(host)['runs']['cold']['actual'])
        for pose,img in cold['cold_images'].items():
            other_views[pose]=bench.evaluate_view(loaded(plan['current'])['views'][pose]['file'],img,
                                                   other['views'][pose]['file'])
        results[tag]=dict(bench=host,checked=stats,second_views=other_views)
    return save(out/'SUMMARY.json',dict(decisions=decision,examples=results,correction=pin(Path(__file__)),previous_refusal=pin(first/"preview.log")))


def evaluate_native(a,b):
    x=np.asarray(a,dtype='<f4')
    return x+(b-x)


if __name__=='__main__':
    ensure_isolated()
    mode,r,*opts=sys.argv[1:]
    print(dict(physical=physical)[mode](Path(r).resolve(strict=True),*opts))

