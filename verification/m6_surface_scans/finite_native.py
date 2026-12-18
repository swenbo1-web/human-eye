"""Independent scratch copy of the finite-observation constructions, using the existing bench."""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,read,save,pin,loaded,ensure_isolated,hashed,need,sources_lock,verify_sources
import bench
import agreement
import uncertainty_run as study
import certified_band as cb
import verify_band as vb
import proof_io as io
import intake


import reading_close as rc
import value_close as vc
import verify_value as vv
import verify_reading as vr
from fractions import Fraction as F


def drive(root,label,site):
    need(Path(label).name==label and label.startswith('finite_storage'))
    need(site in ('G23','H12'))
    tag=site+'-smooth'
    jobs=next(t for k,t,u in study.inputs()if k==tag)
    intake.install(read(root/'runtime/DEPLOY.json'))
    j=jobs[0]
    need(np.array_equal(study.snapshot(root,tag).world,j.xyz))
    if site=='G23':
        path=HERE/'reading.json.gz'
        artifact=io.unbox(path,rc.READING)['cases'][tag]
        ids=artifact['pins']
        inputs=artifact['tests']['1/2000']['result']
        check=pin(root/'READING_RECHECK.json')
        need(check['sha256']=='08abe3f982e6a74b3d707165be009c494cc5bc60d86e02425029b0d360896fce')
        measure=loaded(check)['cases'][tag]['tests']['1/2000']['action']
        need(len(set(ids))==len(ids)==6)
        width=F(1,2000)
        src=root/'trial01'/site/'sources'
    else:
        path=HERE/'value.json.gz'
        inputs=io.unbox(path,vc.VALUE)['cases'][tag]['tests']['all']
        ids=inputs['pins']
        check=pin(root/'VALUE_RECHECK.json')
        need(check['sha256']=='742f3c1467eb1192fff021e7ee2111565b22e45e69a1015c91bfd7fab98f1b01')
        measure=loaded(check)['cases'][tag]['tests']['all']['score']
        proof=io.unbox(HERE/'resolved.json.gz',vv.CLOSED)['cases'][tag+'_all']
        need(vv.check_closure(jobs,inputs,proof)['score']==measure)
        need(len(set(ids))==len(ids)==47)
        width=F(1,500)
        src=root/'transfer'/'trial01'/site/'sources'
    y=io.key(j.xyz,inputs['key'])
    need(not vr.fails(jobs,y,ids,width))
    need(agreement.state(jobs,y)['verified'])
    sig=hashed(y.astype('<f4').tobytes())
    need(sig==inputs['key']['sha256'])
    out=root/label
    out.mkdir()
    path2=out/'stored.npz'
    with path2.open('xb')as handle:
        np.savez(handle,vertices=j.free,D=y[j.free])
    plan=dict(experiment='axial_self_generated',site=site,formula=pin(root/'FORMULA.json'),
        source=pin(path),current=pin(src/'current/SOURCE.json'),target=pin(src/'base/SOURCE.json'),
        second='smooth',keys=pin(path2),pair_label=tag,active=np.flatnonzero(j.moving).tolist(),
        free=j.free.tolist(),worker=pin(HERE/'native_probe.py'),render=True,methods=['D'],keep='D',
        signatures={'D':sig})
    for job,name in zip(jobs,['base','smooth']):
        with np.load(loaded(pin(src/name/'SOURCE.json'))['native']['path'],allow_pickle=False)as z:
            need(np.array_equal(job.target,z['world']) and np.array_equal(job.tri,z['triangles']))
    rules=sources_lock([HERE/n for n in ['lab.py','native_probe.py','bench.py','finite_native.py']])
    lock=save(out/'LOCK.json',dict(method=rules,created_ns=time.time_ns(),site=tag,
        measure=measure,ids=ids,record=pin(path),key=pin(path2),
        radius_mm=float(width),check=check,trial='Both height intervals centered as planned. No new observation.'))
    instance=bench.one(root,out/'trial',site,lock,plan)
    r=bench.assess(instance)
    end=j.xyz.astype('<f4')
    end[:,2]=io.endpoint(j,y)
    arm=r['arms']['D']
    need(hashed(end.tobytes())==arm['world_sha256']and r['changed_weights']==0)
    preview=loaded(loaded(instance)['runs']['preview']['actual'])
    cold=loaded(loaded(instance)['runs']['cold']['actual'])
    need(arm['changed']==measure['moved'] and cold['restored']==preview['keys']['D']['on'])
    ref=read(src/'smooth/SOURCE.json')
    other={k:bench.evaluate_view(loaded(plan['current'])['views'][k]['file'],p,
                    ref['views'][k]['file'])for k,p in cold['cold_images'].items()}
    verify_sources(rules)
    return save(out/'SUMMARY.json',dict(lock=lock,tag=tag,bench=instance,checked=r,second_views=other,
                   assumptions_only=True,edit_authority=False))


if __name__=='__main__':
    ensure_isolated()
    print(drive(Path(sys.argv[1]).resolve(strict=True),sys.argv[2],sys.argv[3]))
