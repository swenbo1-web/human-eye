"""Check correspondence between a material-light witness and real images."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,loaded,pin,save,need,verify,ensure_isolated
import lab,bench

COLD='8e9a865b08bd2ba618fd86225fe5823da581a8e8bd1805f8cb023c1d73ca5a08'
LIGHTS=dict(axis=[0,0,1],left=[-11,0,4],right=[11,0,4])


def take(root,path,orig,views=('front','oblique'),lighting=LIGHTS,samples=16):
    path.mkdir()
    record=save(path/'EXPOSURE.json',dict(method=pin(HERE/'direct_lamp.py'),files=orig,
                 samples=samples,views=views,lighting=lighting))
    binary=loaded(pin(root/'runtime/DEPLOY.json'))['blender']
    proc=lab.batch(path,'light',binary,HERE/'direct_lamp.py',verify(record),record['sha256'])
    result=pin(path/'IMAGES.json')
    return audit(record,result,proc)


def audit(order,result,proc):
    job=loaded(order)
    output=loaded(result)
    need(output['method']==order and output['pid']==proc['pid'])
    rows=output['photos']
    stats=output['states']
    comp={}
    for name,lights in rows.items():
        need(set(lights)==set(rows['before']))
        if name not in ('after','alternative','repeat'):
            continue
        comp[name]={}
        for tag,v in lights.items():
            before=rows['before'][tag]
            target=rows['goal'][tag]
            for t in ('camera','direction'):
                need(before[t]==v[t]==target[t])
            q=np.asarray(job['lighting'][tag.split('_')[0]],float)
            need(np.linalg.norm(q/np.linalg.norm(q)-v['direction'])<1.e-6)
            if name=='repeat':
                need(np.array_equal(bench.rgba(before['file']),bench.rgba(v['file'])))
            comp[name][tag]=bench.evaluate_view(before['file'],v['file'],target['file'])
    return save(verify(order).parent/'SCORE.json',dict(images=result,process=proc,comparison=comp))


def raw_files(cell):
    d=loaded(cell)
    bench_input=pin(verify(cell).parent/'RENDER.json')
    ref=loaded(bench_input)
    need(d['trial']==ref['origin'])
    current=loaded(ref['current'])['source']
    return dict(before=current,after=d['stored'],goal=ref['targets'][0]['file'],repeat=current)


def run(root,sub):
    need(sub.startswith('lamps_')and Path(sub).name==sub)
    path=root/sub
    path.mkdir()
    inp=pin(root/'x/prospect/native_W_001/SUMMARY.json')
    need(inp['sha256']==COLD)
    cases=loaded(inp)['results']
    results={}
    for key in ('X382v-base','X113v-split'):
        results[key]=take(root,path/key,raw_files(cases[key]))
    return save(path/'SUMMARY.json',dict(cases=results,cold=inp,lights=LIGHTS))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),sys.argv[2]))
