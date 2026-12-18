"""Store prior-designated first valid strokes from the new sources. No product tool or user asset."""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,read,save,pin,loaded,verify,ensure_isolated,hashed,need,sources_lock,verify_sources
import bench,lab,proof_io as io
import museum_worker as mw
import verify_museum as vm
import response_trial as rt


def wanted(catalog,evidence,audit):
    versions={}
    arms={}
    for arm in ('R','B'):
        name=next((k for k in catalog['ordered']if audit['cases'][k][arm]['status']=='constructed'),None)
        if name is None:
            arms[arm]=None
            continue
        case=evidence['cases'][name]['arms'][arm][-1]
        row=case['choice']['result']
        step=row['row']['key']
        yes=audit['cases'][name][arm]['rounds'][-1]
        need(row['status']==yes['status']=='constructed'and step['sha256']==yes['key'])
        identify=(name,tuple(row['locations']),step['sha256'])
        code=versions.setdefault(identify,arm)
        arms[arm]=dict(name=name,stored=code,ids=row['locations'],key=step['sha256'])
    return arms


def one(root,out,arm,sel,catalog,evidence,audit,lock):
    name=sel['name']
    site,t=name.split('-')
    line=evidence['cases'][name]['arms'][arm][-1]
    pair=mw.jobs(catalog,name)
    job=pair[0]
    proof=line['choice']['result']['row']
    y=io.key(job.xyz,proof['key'])
    sig=hashed(y.astype('<f4').tobytes())
    need(sig==sel['key'])
    folder=out/arm
    folder.mkdir()
    data=folder/'KEY.npz'
    with data.open('xb')as handle:
        np.savez(handle,vertices=job.free,D=y[job.free])
    src=root/'museum'/'validation'/'trial01'/site/'sources'
    for j,label in zip(pair,('base',t),strict=True):
        with np.load(verify(read(src/label/'SOURCE.json')['native']),allow_pickle=False)as z:
            need(np.array_equal(j.target,z['world'])and np.array_equal(j.tri,z['triangles']))
    plan=dict(experiment='axial_self_generated',site=site,formula=pin(root/'FORMULA.json'),
        source=pin(HERE/'measurements.json.gz'),current=pin(src/'current/SOURCE.json'),
        target=pin(src/'base/SOURCE.json'),second=t,keys=pin(data),pair_label=name,
        active=np.flatnonzero(job.moving).tolist(),free=job.free.tolist(),
        worker=pin(HERE/'native_probe.py'),render=True,methods=['D'],keep='D',signatures={'D':sig})
    before=time.perf_counter()
    trial=bench.one(root,folder/'trial',site,lock,plan)
    elapsed=time.perf_counter()-before
    q=bench.assess(trial)
    f=loaded(trial)['runs']
    pre,cold=[loaded(f[k]['actual'])for k in ('preview','cold')]
    actual=audit['cases'][name][arm]['rounds'][-1]
    end=job.xyz.astype('<f4')
    end[:,2]=io.endpoint(job,y)
    need(hashed(end.tobytes())==q['arms']['D']['world_sha256'])
    need(q['arms']['D']['changed']==actual['vertices']and cold['restored']==pre['keys']['D']['on'])
    need(q['samples']==17 and q['changed_weights']==0)
    config=loaded(lock)
    truth=loaded(loaded(config['locked'])['references'])['cases'][name]
    need([a['file']['sha256']for a in truth]==line['response']['ticket']['binding'])
    request=save(folder/'RENDER.json',dict(targets=truth,current=plan['current'],origin=trial))
    lab.batch(folder,'target',read(root/'runtime/DEPLOY.json')['blender'],
                  HERE/'museum_photo.py',verify(request),request['sha256'])
    photographs=pin(folder/'VIEWED.json')
    seen=loaded(photographs)
    need(len({seen['pid'],cold['pid'],pre['pid']})==3)
    core=loaded(plan['current'])
    results={k:{view:bench.evaluate_view(core['views'][view]['file'],cold['cold_images'][view],shot)
        for view,shot in photos.items()}for k,photos in seen['images'].items()}
    need(len(results)==2)
    doc=dict(lock=lock,version=arm,site=name,plan=sel,trial=trial,actual=actual,stored=cold['model'],
           physical=q,after=cold['cold_images'],true_references=photographs,observed_errors=results,
           trial_s=elapsed,workbench=True,user_edit_authorized=False)
    return save(folder/'VALIDATED.json',doc)


def run(root,digest,label):
    need(Path(label).name==label and label.startswith('native_'))
    base=root/'museum/response_museum'
    original=pin(base/'SEALED.json')
    ref=pin(root/'MUSEUM_RECHECK.json')
    need(ref['sha256']==digest and original['sha256']==vm.SEAL)
    a,b=vm.inputs()
    audit=loaded(ref)
    selected=wanted(a,b,audit)
    out=root/'museum'/label
    out.mkdir()
    rules=sources_lock([HERE/(k+'.py')for k in ('museum_native','museum_photo','verify_museum',
              'bench','native_probe','lab','response_host')])
    lock=save(out/'LOCK.json',dict(locked=original,verify=ref,selected=selected,methods=rules,time_ns=time.time_ns()))
    rows={arm:one(root,out,arm,sel,a,b,audit,lock)for arm,sel in selected.items()if sel and sel['stored']==arm}
    verify_sources(rules)
    return save(out/'SUMMARY.json',dict(lock=lock,strokes=rows,selection=selected))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),*sys.argv[2:]))
