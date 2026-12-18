"""Owner only. A supersampling test of the fixed adversarial reference."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,pin,need,sources_lock,verify_sources,read,loaded,ensure_isolated,hashed
import numpy as np
import sensor_projection as sp
import verify_encoding as ve
import lab
from fractions import Fraction as F

SOURCE='8427007e4b070fc7428ed291dad75f2d1ff7d32d1d48cbf602fe4e47d48095b0'
CLOCK='2ed014f42f3b6138b3f092ae7093977db815d1e594f5409a93d57763dd91d732'


def capture(q,sub):
    need(sub.startswith('quant_photo_')and Path(sub).name==sub)
    folder=q/sub
    folder.mkdir()
    inputs=pin(q/'native_repair_001/314/EXPOSURES.json')
    claims=pin(q/'ENCODING_RECHECK.json')
    need(inputs['sha256']==SOURCE and claims['sha256']==CLOCK)
    files=loaded(inputs)['files']
    assets={k:files[k]for k in ('before','after','repeat')}
    binary=read(q/'runtime/DEPLOY.json')['blender']
    row,y,L=sp.jobs()
    case=ve.examples()['8']
    goal=ve.goal(row,case)[7].astype('<f4')
    shot=loaded(claims)['checks']['front']['examples']['8']
    need(hashed(goal.tobytes())==shot['target']and shot['gain']<0)
    p=F(case['power'])
    note=read(q/'PIXEL_RECHECK.json')['cameras']['front']['shapes']
    expected=dict(before=note['start']['world'],after=note['new']['world'],goal=shot['target'],repeat=note['start']['world'])
    target=folder/'goal.npy'
    with target.open('xb')as f:
        np.save(f,goal,allow_pickle=False)
    fixed=sources_lock([HERE/p for p in ('quant_host.py','quant_capture.py','verify_encoding.py',
                                          'native_probe.py','direct_lamp.py','lab.py','sensor_projection.py')])
    early=[['full',32,314,False],['tile',32,314,True],['medium',512,314,True]]
    actual=[['high',8192,314,True],['fine',32768,314,True],['check',32768,1277,True]]
    order=save(folder/'PRIOR.json',dict(rays=L,strength=case['power'],schedule=[early,actual],source=inputs,
               control=claims,goal=pin(target),methods=fixed,expected=expected,raw=True))
    out={}
    for tag,schedule in [('init',early),('repeat',actual)]:
        path=folder/tag
        path.mkdir()
        init=save(path/'PLAN.json',dict(phase=tag,assets=assets,plan=order,candidate=pin(target),
                   expected=expected,schedule=schedule,rays=L,strength=[float(p),float(1-p)]))
        host=lab.batch(path,'quant',binary,HERE/'quant_host.py',init['path'],init['sha256'])
        need(host['returncode']==0,host['returncode'])
        result=pin(path/'IMAGES.json')
        receipt=loaded(result)
        need(receipt['original']==init and receipt['pid']==host['pid'])
        for role,arr in receipt['arrays'].items():
            need(arr['world']==expected[role])
        assets=receipt['assets']
        out[tag]=dict(proof=result,host=host)
        print(tag,host['elapsed_s'],flush=True)
    verify_sources(fixed)
    return save(folder/'SUMMARY.json',dict(cases=out,plan=order))


if __name__=='__main__':
    ensure_isolated()
    print(capture(Path(sys.argv[1]).resolve(),sys.argv[2]))
