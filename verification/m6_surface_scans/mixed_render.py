"""Owner only. A fixed pair on one development scene, a pair and five lights on another."""
from pathlib import Path
import sys,math,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,read,pin,need,verify,loaded,sources_lock,verify_sources,ensure_isolated
import numpy as np
import several as ms
from several import vr,io
import sky_run,lab,bench,lamp_run,prospect_native as pn

SKY='7e959017975e725c0f0cc89b20ecdb5f1b69df30f9b2e7a30ee5cd3aa19cadb1'
FINAL='87d963f7683b044e4cf58367cf47a66c303dee27b372b32947f41c8587157565'
RELIT='66ec9842d5c90c083048f6bc2c1f4d92022c49e321722f26c8de0c17e571737d'
P='P180v-smooth'
X='X382v-base'


def photo_set(case):
    raw=io.unbox(HERE/'cross_lights.json.gz',sky_run.GRID)['values'][case]
    a,b=raw['rows'][2]['data']['search']['lights']
    lights=dict(first=[a],second=[b],together=[a,b],inner=[[-1,1,1],[1,-1,1]])
    if case==X:
        q=io.unbox(HERE/'sky.json.gz',SKY)['values'][case][1]['note']['lights']
        need(len(q)==5)
        lights['five']=q
    return lights


def material(root,path,stamp):
    note=read(root/'RELIT_RECHECK.json')['cases'][P]['point']['geometry']
    book,source=pn.vp.load()
    cases=loaded(read(root/'prospect/response_prospect/SEALED.json')['issued'])['cases']
    results,allv=vr.load()
    action=results[P]['point']['trial']
    need(note['key']==action['row']['key']['sha256']and not allv[P][1])
    d=dict(source=source['source'],histories={P:{'point':['proof']}},measurements={'proof':dict(evidence=action)})
    return pn.store(root,path,P,'point',book,d,dict(stages=[note],ids=[]),cases[P],stamp)


def inspect(job,host):
    z=loaded(job)
    output=pin(verify(job).parent/'IMAGES.json')
    notes=loaded(output)
    need(notes['pid']==host['pid']and notes['order']==job and host['returncode']==0)
    raw=notes['results']
    chart={}
    for role,n in notes['states'].items():
        need(n['seed']==z['seed'] and n['samples']==z['samples']and n['smooth']==0)
        need(n['shadow']is False and n['bounces']==0 and n['scale']=='Raw')
        need(n['arrays']['faces']==notes['states']['before']['arrays']['faces'])
    for tag,item in raw['before'].items():
        group=z['lights'][tag.split('_')[0]]
        total=sum(math.hypot(*v)for v in group)
        for v,g in zip(group,item['lights'],strict=True):
            need(not g['shadow']and g['angle']==0)
            need(abs(g['power']-math.pi*math.hypot(*v)/total)<1e-6)
            need(np.linalg.norm(np.asarray(v)/math.hypot(*v)-g['axis'])<1e-6)
        for name,body in raw.items():
            need(body[tag]['lights']==item['lights']and body[tag]['camera']==item['camera'])
        need(np.array_equal(bench.rgba(item['file']),bench.rgba(raw['repeat'][tag]['file'])))
        chart[tag]=bench.evaluate_view(item['file'],raw['after'][tag]['file'],raw['goal'][tag]['file'])
    return dict(chart=chart,shots=output,seconds=notes['total_s'],host=host)


def shoot(root,folder,stamp,files,k,samples=32,seed=314):
    folder.mkdir()
    job=save(folder/'EXPOSURES.json',dict(stamp=stamp,files=files,lights=photo_set(k),
              seed=seed,samples=samples,views=['front','oblique']))
    binary=read(root/'runtime/DEPLOY.json')['blender']
    issued=lab.batch(folder,'mix',binary,HERE/'mixed_host.py',verify(job),job['sha256'])
    stats=inspect(job,issued)
    print(k,stats['seconds'],{k:(v['squared_before'],v['squared_after'])for k,v in stats['chart'].items()},flush=True)
    return save(folder/'SCORE.json',stats)


def run(root,sub):
    need(sub.startswith('mixture_photo_')and Path(sub).name==sub)
    folder=root/sub
    folder.mkdir()
    methods=sources_lock([HERE/p for p in ('mixed_render.py','mixed_host.py','direct_lamp.py','prospect_native.py',
                                    'native_probe.py','lamp_run.py','lab.py','bench.py','museum_photo.py')])
    proof=pin(root/'budget_native_001/SUMMARY.json')
    control=pin(root/'RELIT_RECHECK.json')
    need(proof['sha256']==FINAL and control['sha256']==RELIT)
    head=save(folder/'PRIOR.json',dict(methods=methods,proof=proof,prior=control,first=sky_run.GRID,
              additional=SKY,cases=[P,X],selection='disclosed example and largest relative two-light reversal'))
    result=material(root,folder,head)
    trials={P:result,X:loaded(proof)['action']}
    shots={}
    for key,h in trials.items():
        shots[key]=shoot(root,folder/key,head,lamp_run.raw_files(h),key)
    verify_sources(methods)
    return save(folder/'SUMMARY.json',dict(inputs=head,real=trials,observed=shots))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),sys.argv[2]))
