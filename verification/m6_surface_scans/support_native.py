"""Separate storage reproducibility trial after the two label proofs.

No new subject, optimizer call, registration, or permission. This cannot
reclassify the original L experiment. Only the self-generated scratch file
in the new subdirectory is writable by the Blender save script.
"""
from pathlib import Path
import sys
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import read,save,pin,loaded,need,ensure_isolated,HERE,sources_lock,verify_sources,hashed
import bench
import scope_shift
import validation_run as va
import verify_support as audit
import proof_io as io
import intake
from verify_validation import FIELD


def drive(root,label):
    need(Path(label).name==label and label.startswith('post_storage'))
    layer=root/'validation'
    locks=[pin(layer/'eval01/DECISIONS.json'),pin(root/'SUPPORT_RECHECK.json'),pin(HERE/'support.json')]
    need([p['sha256']for p in locks]==[
      'aaf6422c98d5ffbd9b7e177b1a04d50c3a20b9484d980d507694aff1f1054e6d',
      '469ba788d56b85202f6a8aff78a40bce2dc479f8be2c1b014029d3d18cb2e7cd',
      audit.SUPPORT])
    intake.install(read(root/'runtime/DEPLOY.json'))
    place='L205v'
    tag='L205v-smooth'
    sample=io.unbox(HERE/'field.json.gz',FIELD)['pairs'][tag]
    raw=loaded(loaded(locks[0])['sites'][place])
    record=raw['cases']['smooth']
    local=loaded(record)['local']
    state=local['generation']['state']
    reg=raw['registration']
    view,_,at=va.reopen(reg['origin'])
    jobs=tuple(va.get_job(reg['inputs'][k],at)for k in ('base','smooth'))
    j=jobs[0]
    need(sample['status']=='robust_unresolved' and np.array_equal(view.world,j.xyz))
    check=audit.proof(jobs,sample,loaded(locks[2])['shared'])
    need(check==loaded(locks[1])['energy'])
    key=local['saved_numeric']
    y=scope_shift.read_keys(dict(keys=key,D=state),j)
    need(check['signature']==state['key_sha'])
    src=layer/'trial01'/place/'sources'
    plan=dict(experiment='axial_self_generated',site=place,formula=pin(root/'FORMULA.json'),
        source=record,current=pin(src/'current/SOURCE.json'),target=pin(src/'base/SOURCE.json'),
        second='smooth',keys=key,pair_label=tag,active=np.flatnonzero(j.moving).tolist(),
        free=j.free.tolist(),worker=pin(HERE/'native_probe.py'),render=True,methods=['D'],keep='D',
        signatures={'D':state['key_sha']})
    for t in ['base','smooth']:
        meta=loaded(loaded(reg["inputs"][t]["pair"])["registration"])
        for group,label1 in [('current','current'),(t,'historical')]:
            registered=loaded(meta['input'])['sources'][label1]
            original=read(src/group/'SOURCE.json')
            for attr in ('native','source'):
                need(registered[attr]==original[attr])
    out=root/label
    out.mkdir()
    rules=sources_lock(sorted(HERE.glob('*.py')))
    lock=save(out/'LOCK.json',dict(programs=rules,time_ns=time.time_ns(),selection=tag,
        scope='post hoc. Only the previously stored L205v key on a new synthetic copy. Not an extra L choice.',
        gates=locks))
    instance=bench.one(root,out/'cold_control',place,lock,plan)
    r=bench.assess(instance)
    end=j.xyz.astype('<f4')
    end[:,2]=io.endpoint(j,y)
    arm=r['arms']['D']
    need(hashed(end.tobytes())==arm['world_sha256']and r['changed_weights']==0)
    preview=loaded(loaded(instance)['runs']['preview']['actual'])
    cold=loaded(loaded(instance)['runs']['cold']['actual'])
    need(arm['changed']==32 and cold['restored']==preview['keys']['D']['on'])
    ref=read(src/'smooth/SOURCE.json')
    other={k:bench.evaluate_view(loaded(plan['current'])['views'][k]['file'],p,
                    ref['views'][k]['file'])for k,p in cold['cold_images'].items()}
    verify_sources(rules)
    return save(out/'SUMMARY.json',dict(lock=lock,tag=tag,bench=instance,checked=r,second_views=other,
        support=check,proof_for_endpoint_only=True,edit_authority=False))


if __name__=='__main__':
    ensure_isolated()
    print(drive(Path(sys.argv[1]).resolve(strict=True),sys.argv[2]))
