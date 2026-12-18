"""Post-reveal same-budget key on the largest verified P discrepancy. No new planning."""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,verify,loaded,pin,save,read,sources_lock,verify_sources,ensure_isolated,hashed
import verify_gap as vg
import verify_prospect as vp
import lab
import bench


def store_adjusted(root,path,case,a,d,struct,check,truth,stamp):
    arm="matched"
    io=vp.ec.io
    j=vp.ec.pc.job(a,case)
    folder=path/arm
    folder.mkdir()
    j0,h0,ans,both,yy=vg.g.pair(a,d,case)
    need(np.array_equal(j0.xyz,j.xyz)and h0==['H','C']and len(both)==16)
    step=struct['key']
    need(struct['status']=='constructed'and step['sha256']==check['key'])
    end=dict(status=struct['status'],source="union under original H limits",
             vertices=check['candidate']['moved'],key=check['key'],
             size=len(both),certified_actual_lower_mm=check['gains_lower_mm'][2])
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
        source=pin(HERE/'same.json.gz'),current=pin(src/'current/SOURCE.json'),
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
    obj=dict(lock=stamp,arm=arm,case=case,ids=sorted(both),terminal=end,trial=trial,stored=cold['model'],
             physical_vs_nominal=q,after=cold['cold_images'],target=images,images_vs_actual=notes,
             workbench=True,user_edit_authorized=False)
    return save(folder/'VALIDATED.json',obj)



def run(root,name):
    import prospect_native as pn
    need(name.startswith('after_gap_')and Path(name).name==name)
    research=root/'prospect'
    audit=pin(root/'PROSPECT_RECHECK.json')
    mark=loaded(audit)
    need(mark['scores']==vp.DIGEST)
    prior=pin(root/'GAP_RECHECK.json')
    need(prior['sha256']=='cfe0fbb7ff99cff149641c3d3f600184c184b6a53fb6584c375f86fb9aa881cd')
    rows=loaded(prior)['rows']
    case=max(rows,key=lambda k:rows[k]['additional_fixed_lower_mm'])
    need(case=='P171v-smooth'and case==max(rows,key=lambda k:rows[k]['additional_later_lower_mm']))
    a,d=vp.load()
    source=pin(research/'response_prospect'/'SEALED.json')
    need(source==dict(d['protected'],path=source['path']))
    targets=loaded(loaded(source)['issued'])['cases'][case]
    adjusted=vp.ec.io.unbox(HERE/'same.json.gz',vg.MATCHED)['cases'][case]
    path=research/name
    path.mkdir()
    files=sources_lock([HERE/(f+'.py')for f in ('native_probe','prospect_native','museum_photo',
                    'verify_prospect','bench','lab','response_host','prospect_protocol','verify_gap','storage_gap')])
    stamp=save(path/'LOCK.json',dict(audit=audit,check=prior,source=source,methods=files,
           posthoc='largest gap by both post-reveal bounds',selection=case,at_ns=time.time_ns()))
    results={}
    for arm in ('H','C'):
        cell=mark['cases'][case][arm]
        need(cell['solved'])
        results[arm]=pn.store(root,path,case,arm,a,d,cell,targets,stamp)
        print(arm,loaded(results[arm])['images_vs_actual'],flush=True)
    adj=store_adjusted(root,path,case,a,d,adjusted,rows[case],targets,stamp)
    print(loaded(adj)['images_vs_actual'],flush=True)
    results['matched']=adj
    first,*others=[loaded(loaded(v)['target'])['images']['true0']for v in results.values()]
    for second in others:
        need(set(first)==set(second) and all(np.array_equal(bench.rgba(first[v]),bench.rgba(second[v]))for v in first))
    verify_sources(files)
    return save(path/'SUMMARY.json',dict(lock=stamp,case=case,results=results))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),sys.argv[2]))
