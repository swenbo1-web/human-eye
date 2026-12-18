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


def test_site(root,where,site,other):
    item=pair(root,site,other)
    if item is None:
        return dict(status="source_unavailable")
    jobs,keys,rows=item
    need(all(d['visibility']['ok']for d in rows))
    y,r=ag.evaluate_pair(jobs,keys)
    r['common_sign']=jobs[0].sign
    r['left_hypothesis']="Q" if other=="cross" else "base"
    r['right_hypothesis']="T" if other=="cross" else other
    r['one_at_a_time']=[q['can_reach'] for q in rows]
    r['one_at_a_time_upper_mm']=min(q['proof']['max_gain_mm'] for q in rows)
    r['one_at_a_time_floor_mm']=min(q['proof']['proved_gain_mm'] for q in rows)
    r['differs_in_support']=not np.array_equal(jobs[0].support,jobs[1].support)
    r['role']='no_edit_authorization'
    r['coupled_upper_mm']=min(r['one_at_a_time_upper_mm'],r['upper']['upper_mm'])
    r['status']=r['classification']
    need(r['verified_mm']<=r['coupled_upper_mm'])
    if r['coupled_upper_mm']<=ag.TAU:
        r['status']='excluded'
    if r['status']=='common':
        need('excluded' not in r['one_at_a_time'])
        view=inputs.current(root,site)
        need(np.array_equal(view.world,jobs[0].xyz) and np.array_equal(view.faces,jobs[0].tri))
        r['visibility']=[stroke_run.endpoint(j,view,y) for j in jobs]
        if not all(q['ok']for q in r['visibility']):
            r['status']='end_unproved'
    r['motion']=normal_run.save_keys(where,jobs[0],{'D':y})
    return r


def run(root,dep,part):
    prior=inputs.indices(root)
    data=inputs.index(root)
    need(len(data)==31)
    dest=root/part
    dest.mkdir()
    lock=save(dest/'LOCK.json',dict(tests=prior,files=method(),since_ns=time.time_ns(),
                   sequence=['split','smooth','cross'],repetition='post_hoc'))
    cones.runtime(Path(dep).resolve(strict=True))
    intake.install(read(root/'runtime/DEPLOY.json'))
    cases={}
    for site in sorted(data):
        results={}
        before=time.perf_counter()
        for tag in (("split","smooth","cross") if site[0]!="J" else ("cross",)):
            name=site+'-'+tag
            conclusion=test_site(root,dest/(name+'.npz'),site,tag)
            cases[name]=save(dest/(name+'.json'),conclusion)
            results[tag]=conclusion["status"]
        print(site,round(time.perf_counter()-before,2),results,flush=True)
    need(len(cases)==59)
    verify_sources(loaded(lock)['files'])
    need(inputs.indices(root)==prior)
    return save(dest/'DECISIONS.json',dict(cases=cases,lock=lock))


def physical(root,source,h,destination):
    decision=pin(root/source/'DECISIONS.json')
    need(decision['sha256']==h)
    collection=loaded(decision)
    lock=loaded(collection['lock'])
    verify_sources(lock['files'])
    out=root/destination
    out.mkdir()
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
        plan.update(site=tag,source=entry,selection='common_pair_uses_D_slot',second=t)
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
    return save(out/'SUMMARY.json',dict(decisions=decision,examples=results))


def evaluate_native(a,b):
    x=np.asarray(a,dtype='<f4')
    return x+(b-x)


if __name__=='__main__':
    ensure_isolated()
    mode,r,*opts=sys.argv[1:]
    print(dict(run=run,physical=physical)[mode](Path(r).resolve(strict=True),*opts))
