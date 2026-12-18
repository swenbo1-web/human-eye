"""One fixed matched comparison of original and densified actions. Private CPU."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import HERE,loaded,pin,hashed,save,verify,need,ensure_isolated,sources_lock,verify_sources
from match_native import mt,dn,DATA
import mixed_render as mr
import lab
from verify_carry import DIGEST

ORIGINALS={mr.P:'7cf66535d5e69d21ba88229c348aa0a6e356e656d074e645926bcb5099bbb8f4',
           mr.X:'4174fe35626f16319b42556eb0ad286187a6f91c8159fbb63aa6db207c815931'}
MATCH='7e7344103e213cdbf7bc2814abd04bbf2a422e609a9dfca9c4bf03e09d3a1bff'


def array(x):
    return hashed(np.ascontiguousarray(x,dtype='<f4').tobytes())


def main(root,sub):
    out=root/sub
    need(out.resolve().parent==root and sub.startswith('carry_photo_'))
    origin=pin(root/'match_native_001/SUMMARY.json')
    need(origin['sha256']==MATCH)
    basics=loaded(origin)['records']
    table={r[0]:r for r in mt.ms.cases()}
    archive=mt.ms.io.unbox(HERE/'reached.json.gz',DATA)['cases']
    engine=loaded(pin(root/'runtime/DEPLOY.json'))['blender']
    parent={k:pin(root/'repeat_mix_001'/'128'/k/'IMAGES.json')for k in ORIGINALS}
    need({k:v['sha256']for k,v in parent.items()}==ORIGINALS)
    sources=sources_lock([HERE/x for x in ('carry_host.py','carry_shoot.py','mixed_host.py',
        'mixed_render.py','native_probe.py','direct_lamp.py','density_host.py','density_native.py','lab.py')])
    need(pin(HERE/'carry.json.gz')['sha256']==DIGEST)
    out.mkdir()
    order=save(out/'STUDY.json',dict(binary=engine,original=parent,child=origin,proof=DIGEST,
                  selection='both previously reported mixed-light scenes, both cameras, all old lights',
                  endpoints=['same camera settings, sun configurations, material and sample seed',
                             'SSE signs and sparse paired pixel changes in full stored RGB'],sources=sources))
    jobs={}
    for k in ORIGINALS:
        a=loaded(parent[k])
        z=loaded(a['order'])
        need(z['samples']==128 and z['seed']==42721 and z['lights']==mr.photo_set(k))
        B,T,p,g,hits=mt.product(table[k],archive[k]['plan'])
        R=B.R
        j=R.j
        for tag,x in (('before',R.base),('after',R.y),('goal',g)):
            need(a['states'][tag]['arrays']['world']==array(x[:j.n]))
        ref=dn.submit(engine,out/(k+'-goal'),k,k+'-goal',T,R.P,g,g.astype('<f4'),
                      np.ones(len(g),bool),g,order)
        before,after=(loaded(basics[k]['cold'])['readings'][v]['stamps']for v in ('0.0','1.0'))
        goal=loaded(ref['cold'])['readings']['1.0']['stamps']
        for tag,x in ((before,R.base),(after,R.y),(goal,g)):
            need(tag['world']==array(x))
        fl=basics[k]['file']
        folder=out/k
        folder.mkdir()
        job=save(folder/'EXPOSURES.json',dict(stamp=order,
             files=dict(after=fl,before=fl,goal=ref['file'],repeat=fl),
             stamps=dict(after=after,before=before,goal=goal,repeat=before),
             lights=z['lights'],seed=z['seed'],samples=z['samples'],views=z['views']))
        result=lab.batch(folder,'repeat',engine,HERE/'carry_host.py',verify(job),job['sha256'])
        score=mr.inspect(job,result)
        jobs[k]=save(folder/'SCORE.json',dict(evidence=score,reference=ref))
        print(k,{key:(v['squared_before'],v['squared_after'])for key,v in score['chart'].items()},flush=True)
    verify_sources(sources)
    print(save(out/'SUMMARY.json',dict(plan=order,jobs=jobs)))


if __name__=='__main__':
    ensure_isolated()
    main(Path(sys.argv[1]).resolve(strict=True),sys.argv[2])
