"""Independent scratch copy of the six-location result, using the existing bench."""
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


PRECISE='de19088ac720222d5915a89466e6557c7b69dc690c5783d2bea72929d66c1322'


def drive(root,label):
    need(Path(label).name==label and label.startswith('six_storage'))
    site='G23'
    tag=site+'-smooth'
    path=HERE/'precise.json.gz'
    inputs=io.unbox(path,PRECISE)['cases'][tag]['tests']['F']
    jobs=next(t for k,t,u in study.inputs()if k==tag)
    intake.install(read(root/'runtime/DEPLOY.json'))
    j=jobs[0]
    need(np.array_equal(study.snapshot(root,tag).world,j.xyz))
    ids=inputs['pins']
    need(len(set(ids))==len(ids)==6)
    y,measure=vb.result_key(cb.Band(jobs,ids),inputs,False)
    need(agreement.state(jobs,y)['verified'])
    sig=hashed(y.astype('<f4').tobytes())
    need(sig==inputs['key']['sha256'])
    src=root/'trial01'/site/'sources'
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
    rules=sources_lock([HERE/n for n in ['lab.py','native_probe.py','bench.py','evidence_native.py']])
    lock=save(out/'LOCK.json',dict(method=rules,created_ns=time.time_ns(),site=tag,
        measure=measure,ids=ids,record=pin(path),key=pin(path2),
        trial='Ideal exact data on both hypothetical targets. No new real observation.'))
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
    print(drive(Path(sys.argv[1]).resolve(strict=True),sys.argv[2]))
