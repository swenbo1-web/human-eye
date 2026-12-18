"""Store the first Z and H successful result reached with readings in fresh copies."""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,verify,loaded,pin,save,read,sources_lock,verify_sources,ensure_isolated,hashed
import verify_prospect as vp
import lab
import bench


def store(root,path,case,arm,a,d,stat,truth,stamp):
    io=vp.ec.io
    j=vp.ec.pc.job(a,case)
    folder=path/arm
    folder.mkdir()
    end=stat['stages'][-1]
    last=d['histories'][case][arm][-1]
    report=d['measurements'][last]['evidence']
    step=report['row']['key']
    need(end['status']==report['status']=='constructed'and step['sha256']==end['key'])
    h=io.key(j.xyz,step)
    sig=hashed(h.astype('<f4').tobytes())
    need(sig==end['key'])
    key=folder/'KEY.npz'
    with key.open('xb')as f:
        np.savez(f,vertices=j.free,D=h[j.free])
    name,tag=case.split('-')
    src=root/'prospect/validation/trial01'/name/'sources'
    ref=pin(src/tag/'SOURCE.json')
    need(truth['original']==ref and truth['file']['sha256']==d['source'][case])
    with np.load(verify(loaded(ref)['native']),allow_pickle=False)as z:
        need(np.array_equal(j.target,z['world'])and np.array_equal(j.tri,z['triangles']))
    plan=dict(experiment='axial_self_generated',site=name,formula=pin(root/'FORMULA.json'),
        source=pin(HERE/'later_evidence.json.gz'),current=pin(src/'current/SOURCE.json'),
        target=ref,second=tag,keys=pin(key),pair_label=case,
        active=np.flatnonzero(j.moving).tolist(),free=j.free.tolist(),
        worker=pin(HERE/'native_probe.py'),render=True,methods=['D'],keep='D',signatures={'D':sig})
    trial=bench.one(root,folder/'trial',name,stamp,plan)
    q=bench.assess(trial)
    f=loaded(trial)['runs']
    pre,cold=[loaded(f[k]['actual'])for k in ('preview','cold')]
    v=j.xyz.astype('<f4')
    v[:,2]=io.endpoint(j,h)
    need(hashed(v.tobytes())==q['arms']['D']['world_sha256'])
    need(q['arms']['D']['changed']==end['vertices']and cold['restored']==pre['keys']['D']['on'])
    need(q['samples']==17 and q['changed_weights']==0)
    request=save(folder/'RENDER.json',dict(targets=[truth],current=plan['current'],origin=trial))
    lab.batch(folder,'target',read(root/'runtime/DEPLOY.json')['blender'],
                       HERE/'museum_photo.py',verify(request),request['sha256'])
    images=pin(folder/'VIEWED.json')
    seen=loaded(images)
    need(len({seen['pid'],cold['pid'],pre['pid']})==3)
    core=loaded(plan['current'])
    notes={v:bench.evaluate_view(core['views'][v]['file'],cold['cold_images'][v],shot)
                         for v,shot in seen['images']['true0'].items()}
    obj=dict(lock=stamp,arm=arm,case=case,ids=stat['ids'],terminal=end,trial=trial,stored=cold['model'],
             physical_vs_nominal=q,after=cold['cold_images'],target=images,images_vs_actual=notes,
             workbench=True,user_edit_authorized=False)
    return save(folder/'VALIDATED.json',obj)


def run(root,digest,sub):
    need(sub.startswith('native_')and Path(sub).name==sub)
    research=root/'prospect'
    audit=pin(root/'LATER_RECHECK.json')
    need(audit['sha256']==digest)
    mark=loaded(audit)
    a=vp.ec.io.unbox(HERE/'later.json.gz',mark['chart'])
    d=vp.ec.io.unbox(HERE/'later_evidence.json.gz',mark['scores'])
    cases=mark['cases']
    eligible=[k for k in a['ordered'] if 'Z'in cases[k]and cases[k]['Z']['solved']and cases[k]['Z']['read']>0]
    need(eligible,'No post-measurement native witness')
    case=eligible[0]
    source=pin(research/'response_prospect'/'SEALED.json')
    need(source==dict(d['protected'],path=source['path']))
    targets=loaded(loaded(source)['issued'])['cases'][case]
    path=research/sub
    path.mkdir()
    files=sources_lock([HERE/(f+'.py')for f in ('native_probe','later_native','museum_photo',
                        'verify_prospect','later_verify','bench','lab','response_host','prospect_protocol')])
    lock=save(path/'LOCK.json',dict(audit=audit,source=source,methods=files,first=case,at_ns=time.time_ns()))
    results={}
    for arm in ('H','Z'):
        cell=mark['cases'][case][arm]
        if cell['solved']:
            results[arm]=store(root,path,case,arm,a,d,cell,targets,lock)
    if len(results)==2:
        first,second=[loaded(loaded(v)['target'])['images']['true0']for v in results.values()]
        need(set(first)==set(second) and all(np.array_equal(bench.rgba(first[v]),bench.rgba(second[v]))for v in first))
    verify_sources(files)
    return save(path/'SUMMARY.json',dict(lock=lock,case=case,results=results))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),*sys.argv[2:]))
